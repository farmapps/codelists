// Command spacepub publishes selected code list records to an atproto member
// space with a public read policy, creating the space when it does not exist.
//
// Run it from the repository root:
//
//	go run ./tools/spacepub -set "docs/min clset.txt"
//	go run ./tools/spacepub CL363 CL020 cropType
//
// Another family of code lists in the same structure, e.g. the Farmapps lists:
//
//	go run ./tools/spacepub -prefix org.farmapps.codelists. -skey main \
//	  -space-lexicon ../farmapps/lexicons/org/farmapps/codelists/space.json \
//	  -records ../farmapps/data/codelists ctgbProduct
//
// By default the records are uploaded in one com.atproto.space.importRepo call
// (a STAR archive of the account's whole repo in the space), which is not
// subject to the per-record write rate limits. -method writes uses
// com.atproto.space.applyWrites instead, which only sends the changes.
//
// The account is taken from -username/-password, or from the CODELIST_USERNAME
// and CODELIST_PASSWORD environment variables (an app password is recommended).
package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"reflect"
	"slices"
	"sort"
	"strings"
	"time"

	"github.com/bluesky-social/indigo/atproto/atclient"
	"github.com/bluesky-social/indigo/atproto/atdata"
	"github.com/bluesky-social/indigo/atproto/identity"
	"github.com/bluesky-social/indigo/atproto/spaces/lthash"
	"github.com/bluesky-social/indigo/atproto/syntax"
	"github.com/bluesky-social/indigo/dasl/star"
	"github.com/ipfs/go-cid"
	"github.com/multiformats/go-multihash"
)

// defaultPrefix is the NSID prefix of the AgroConnect code lists; -prefix publishes
// another family of code lists in the same structure (org.farmapps.codelists.).
const defaultPrefix = "nl.agroconnect.codelist."

type options struct {
	prefix                      string
	username, password, pdsHost string
	spaceType, skey             string
	recordsDir, configPath      string
	spaceLexicon, setFile       string
	method, starOut             string
	all, dryRun, prune          bool
	updatePolicy, allowUndecl   bool
	batch                       int
}

func main() {
	var o options
	flag.StringVar(&o.username, "username", envFirst("CODELIST_USERNAME", "GOAT_USERNAME", "ATP_USERNAME"), "account handle or DID (env CODELIST_USERNAME)")
	flag.StringVar(&o.password, "password", envFirst("CODELIST_PASSWORD", "GOAT_PASSWORD", "ATP_PASSWORD"), "account app password (env CODELIST_PASSWORD)")
	flag.StringVar(&o.pdsHost, "pds-host", "", "PDS URL; resolved from the account when empty")
	flag.StringVar(&o.prefix, "prefix", defaultPrefix, "NSID prefix of the code list collections")
	flag.StringVar(&o.spaceType, "space-type", "", "space type NSID (default: <prefix>space)")
	flag.StringVar(&o.skey, "skey", "min", "space key")
	flag.StringVar(&o.recordsDir, "records", "records", "records directory")
	flag.StringVar(&o.configPath, "config", "tools/codelists.json", "conversion config (maps CL numbers to lexicons)")
	flag.StringVar(&o.spaceLexicon, "space-lexicon", "lexicons/nl/agroconnect/codelist/space.json", "space declaration; selected collections must be declared in it")
	flag.StringVar(&o.setFile, "set", "", "file with one code list (CL number or lexicon name) per line")
	flag.StringVar(&o.method, "method", "import", "import: one importRepo call with the whole repo (no write rate limits); writes: applyWrites with only the changes")
	flag.StringVar(&o.starOut, "star-out", "", "also write the STAR archive to this file (import method)")
	flag.BoolVar(&o.all, "all", false, "publish every converted code list")
	flag.BoolVar(&o.dryRun, "dry-run", false, "show what would change without writing")
	flag.BoolVar(&o.prune, "prune", false, "delete records of the selected collections that no longer exist locally")
	flag.BoolVar(&o.updatePolicy, "update-policy", false, "switch an existing space to a public-read member space policy")
	flag.BoolVar(&o.allowUndecl, "allow-undeclared", false, "allow collections that the space declaration does not list")
	flag.IntVar(&o.batch, "batch", 200, "writes per applyWrites call (writes method)")
	flag.Usage = func() {
		fmt.Fprintf(flag.CommandLine.Output(), "usage: spacepub [flags] [CLnnn|lexicon ...]\n\n")
		flag.PrintDefaults()
	}
	flag.Parse()

	if err := run(context.Background(), o, flag.Args()); err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
}

func envFirst(names ...string) string {
	for _, n := range names {
		if v := os.Getenv(n); v != "" {
			return v
		}
	}
	return ""
}

// records maps collection -> record key -> record JSON.
type records map[string]map[string]json.RawMessage

func run(ctx context.Context, o options, args []string) error {
	if o.prefix == "" {
		o.prefix = defaultPrefix
	}
	if !strings.HasSuffix(o.prefix, ".") {
		o.prefix += "."
	}
	if o.spaceType == "" {
		o.spaceType = o.prefix + "space"
	}
	if o.method != "import" && o.method != "writes" {
		return errors.New("-method must be import or writes")
	}
	if o.batch < 1 || o.batch > 200 {
		return errors.New("-batch must be between 1 and 200")
	}
	if _, err := syntax.ParseNSID(o.spaceType); err != nil {
		return fmt.Errorf("-space-type: %w", err)
	}
	if _, err := syntax.ParseRecordKey(o.skey); err != nil {
		return fmt.Errorf("-skey: %w", err)
	}

	lexicons, err := selectLists(o, args)
	if err != nil {
		return err
	}
	if len(lexicons) == 0 {
		return errors.New("nothing selected: give code lists as arguments, -set or -all")
	}
	if err := checkDeclared(o, lexicons); err != nil {
		return err
	}

	local := records{}
	var colls []string
	total := 0
	for _, lex := range lexicons {
		coll := o.prefix + lex
		recs, err := loadRecords(filepath.Join(o.recordsDir, lex), coll)
		if err != nil {
			return err
		}
		local[coll] = recs
		colls = append(colls, coll)
		total += len(recs)
	}
	fmt.Printf("selected %d code lists, %d records\n", len(colls), total)

	if o.username == "" || o.password == "" {
		return errors.New("username and password are required (-username/-password or CODELIST_USERNAME/CODELIST_PASSWORD)")
	}
	client, err := login(ctx, o)
	if err != nil {
		return fmt.Errorf("login: %w", err)
	}
	did := client.AccountDID.String()
	space := syntax.NewSpaceRef(*client.AccountDID, syntax.NSID(o.spaceType), syntax.RecordKey(o.skey)).String()
	fmt.Printf("account %s on %s\nspace %s\n", did, client.Host, space)

	exists, err := ensureSpace(ctx, client, o, space)
	if err != nil {
		return err
	}
	remote := records{}
	if exists {
		// The import method replaces the whole repo, so it needs every collection.
		only := colls
		if o.method == "import" {
			only = nil
		}
		if remote, err = listRecords(ctx, client, space, did, only); err != nil {
			return fmt.Errorf("listRecords: %w", err)
		}
	}

	var sum diffCounts
	plans := map[string]plan{}
	for _, coll := range colls {
		p := diff(local[coll], remote[coll], o.prune)
		plans[coll] = p
		sum.add(p)
		msg := fmt.Sprintf("%-48s %5d local, %5d in space: %d new, %d changed, %d deleted", coll, len(local[coll]), len(remote[coll]), len(p.create), len(p.update), len(p.del))
		if p.stale > 0 {
			msg += fmt.Sprintf(" (%d stale, use -prune to delete)", p.stale)
		}
		fmt.Println(msg)
	}
	changes := sum.created + sum.updated + sum.deleted
	verb := "done"
	if o.dryRun {
		verb = "dry run"
	}
	defer func() {
		fmt.Printf("%s: %d created, %d updated, %d deleted, %d unchanged\n", verb, sum.created, sum.updated, sum.deleted, sum.unchanged)
	}()
	if changes == 0 && o.starOut == "" {
		fmt.Println("nothing to change")
		return nil
	}

	if o.method == "writes" {
		if o.dryRun {
			return nil
		}
		return applyWrites(ctx, client, o, space, did, colls, local, plans)
	}
	return importRepo(ctx, client, o, space, did, colls, local, remote, plans, changes)
}

type plan struct {
	create, update, del []string
	unchanged, stale    int
}

type diffCounts struct{ created, updated, deleted, unchanged int }

func (d *diffCounts) add(p plan) {
	d.created += len(p.create)
	d.updated += len(p.update)
	d.deleted += len(p.del)
	d.unchanged += p.unchanged
}

func diff(local, remote map[string]json.RawMessage, prune bool) plan {
	var p plan
	for _, rkey := range sortedKeys(local) {
		old, ok := remote[rkey]
		switch {
		case !ok:
			p.create = append(p.create, rkey)
		case !sameJSON(old, local[rkey]):
			p.update = append(p.update, rkey)
		default:
			p.unchanged++
		}
	}
	for _, rkey := range sortedKeys(remote) {
		if _, ok := local[rkey]; ok {
			continue
		}
		if prune {
			p.del = append(p.del, rkey)
		} else {
			p.stale++
		}
	}
	return p
}

func applyWrites(ctx context.Context, c *atclient.APIClient, o options, space, did string, colls []string, local records, plans map[string]plan) error {
	for _, coll := range colls {
		p := plans[coll]
		var writes []map[string]any
		for _, rkey := range p.create {
			writes = append(writes, map[string]any{"$type": "com.atproto.space.applyWrites#create", "collection": coll, "rkey": rkey, "value": local[coll][rkey]})
		}
		for _, rkey := range p.update {
			writes = append(writes, map[string]any{"$type": "com.atproto.space.applyWrites#update", "collection": coll, "rkey": rkey, "value": local[coll][rkey]})
		}
		for _, rkey := range p.del {
			writes = append(writes, map[string]any{"$type": "com.atproto.space.applyWrites#delete", "collection": coll, "rkey": rkey})
		}
		for start := 0; start < len(writes); start += o.batch {
			end := min(start+o.batch, len(writes))
			body := map[string]any{"space": space, "repo": did, "writes": writes[start:end]}
			if err := withRetry(ctx, func() error {
				return c.Post(ctx, "com.atproto.space.applyWrites", body, nil)
			}); err != nil {
				return fmt.Errorf("%s: applyWrites: %w", coll, err)
			}
		}
	}
	return nil
}

// importRepo uploads the account's complete repo in the space as a STAR
// archive. An import replaces the whole repo, so records of collections that
// were not selected are carried over from the space unchanged.
func importRepo(ctx context.Context, c *atclient.APIClient, o options, space, did string, colls []string, local, remote records, plans map[string]plan, changes int) error {
	want := records{}
	for coll, recs := range remote {
		// Records published from the space configuration (policy, members)
		// are managed by the PDS and dropped from imports.
		if strings.HasPrefix(coll, "com.atproto.") {
			continue
		}
		want[coll] = maps(recs)
	}
	for _, coll := range colls {
		recs := want[coll]
		if recs == nil || o.prune {
			recs = map[string]json.RawMessage{}
		}
		for rkey, v := range local[coll] {
			recs[rkey] = v
		}
		want[coll] = recs
	}
	n := 0
	for coll, recs := range want {
		n += len(recs)
		if !slices.Contains(colls, coll) && len(recs) > 0 {
			fmt.Printf("%-48s %5d records kept as they are\n", coll, len(recs))
		}
	}

	archive, err := buildRepoStar(did, space, want)
	if err != nil {
		return err
	}
	fmt.Printf("STAR archive: %d records, %d bytes\n", n, len(archive))
	if o.starOut != "" {
		if err := os.WriteFile(o.starOut, archive, 0o644); err != nil {
			return err
		}
		fmt.Println("wrote", o.starOut)
	}
	if o.dryRun || changes == 0 {
		return nil
	}

	req := atclient.NewAPIRequest(atclient.MethodProcedure, "com.atproto.space.importRepo", bytes.NewReader(archive))
	req.Headers.Set("Content-Type", star.MediaType)
	resp, err := c.Do(ctx, req)
	if err != nil {
		return fmt.Errorf("importRepo: %w", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode > 299 {
		var eb atclient.ErrorBody
		body, _ := io.ReadAll(resp.Body)
		if json.Unmarshal(body, &eb) != nil || eb.Name == "" {
			eb.Name, eb.Message = http.StatusText(resp.StatusCode), strings.TrimSpace(string(body))
		}
		return fmt.Errorf("importRepo: %w", eb.APIError(resp.StatusCode))
	}
	fmt.Println("imported")

	// Check that the space now holds what was sent.
	got, err := listRecords(ctx, c, space, did, colls)
	if err != nil {
		return fmt.Errorf("checking import: %w", err)
	}
	for _, coll := range colls {
		if len(got[coll]) != len(want[coll]) {
			return fmt.Errorf("after import %s has %d records, expected %d", coll, len(got[coll]), len(want[coll]))
		}
	}
	return nil
}

func maps(m map[string]json.RawMessage) map[string]json.RawMessage {
	out := make(map[string]json.RawMessage, len(m))
	for k, v := range m {
		out[k] = v
	}
	return out
}

var cidBuilder = cid.NewPrefixV1(cid.DagCBOR, multihash.SHA2_256)

// buildRepoStar encodes a space repo as an "atproto-space-repo" STAR archive:
// the commit as metadata, then one pair per record with key
// "<collection>/<rkey>" and the record's DRISL (DAG-CBOR) bytes as value, in
// strict byte order. The commit's data is the SHA-256 of the LtHash over the
// elements "<collection>/<rkey>/<record CID>".
func buildRepoStar(did, space string, recs records) ([]byte, error) {
	type pair struct {
		key string
		val []byte
	}
	var pairs []pair
	set := lthash.New()
	for coll, byKey := range recs {
		for rkey, raw := range byKey {
			obj, err := atdata.UnmarshalJSON(raw)
			if err != nil {
				return nil, fmt.Errorf("%s/%s: %w", coll, rkey, err)
			}
			val, err := atdata.MarshalCBOR(obj)
			if err != nil {
				return nil, fmt.Errorf("%s/%s: %w", coll, rkey, err)
			}
			c, err := cidBuilder.Sum(val)
			if err != nil {
				return nil, err
			}
			key := coll + "/" + rkey
			set.Add([]byte(key + "/" + c.String()))
			pairs = append(pairs, pair{key, val})
		}
	}
	sort.Slice(pairs, func(i, j int) bool { return pairs[i].key < pairs[j].key })

	digest := set.Sum256()
	meta, err := atdata.MarshalCBOR(map[string]any{
		"$type": "atproto-space-repo",
		"ver":   int64(1),
		"repo":  did,
		"space": space,
		"rev":   syntax.NewTIDNow(0).String(),
		"data":  atdata.Bytes(digest[:]),
	})
	if err != nil {
		return nil, err
	}
	var buf bytes.Buffer
	w := star.NewWriter(&buf)
	if err := w.WriteMeta(meta); err != nil {
		return nil, err
	}
	for _, p := range pairs {
		if err := w.WritePair([]byte(p.key), p.val); err != nil {
			return nil, fmt.Errorf("%s: %w", p.key, err)
		}
	}
	if err := w.Close(); err != nil {
		return nil, err
	}
	return buf.Bytes(), nil
}

// selectLists turns the arguments, -set file and -all flag into a sorted list
// of lexicon names (the part after the NSID prefix).
func selectLists(o options, args []string) ([]string, error) {
	var cfg struct {
		Lists map[string]struct {
			Lexicon string `json:"lexicon"`
		} `json:"lists"`
		Skip map[string]struct {
			Reason string `json:"reason"`
		} `json:"skip"`
	}
	data, err := os.ReadFile(o.configPath)
	if err != nil {
		return nil, err
	}
	if err := json.Unmarshal(data, &cfg); err != nil {
		return nil, fmt.Errorf("%s: %w", o.configPath, err)
	}

	names := slices.Clone(args)
	if o.setFile != "" {
		f, err := os.Open(o.setFile)
		if err != nil {
			return nil, err
		}
		sc := bufio.NewScanner(f)
		for sc.Scan() {
			line := strings.TrimSpace(sc.Text())
			if line != "" && !strings.HasPrefix(line, "#") {
				names = append(names, line)
			}
		}
		f.Close()
		if err := sc.Err(); err != nil {
			return nil, err
		}
	}
	if o.all {
		for _, l := range cfg.Lists {
			names = append(names, l.Lexicon)
		}
	}

	seen := map[string]bool{}
	var out []string
	for _, n := range names {
		lex := strings.TrimPrefix(n, o.prefix)
		if cl := strings.ToUpper(n); strings.HasPrefix(cl, "CL") {
			if l, ok := cfg.Lists[cl]; ok {
				lex = l.Lexicon
			} else if s, ok := cfg.Skip[cl]; ok {
				fmt.Fprintf(os.Stderr, "skipping %s: not converted (%s)\n", cl, s.Reason)
				continue
			} else {
				return nil, fmt.Errorf("unknown code list %s", n)
			}
		}
		if st, err := os.Stat(filepath.Join(o.recordsDir, lex)); err != nil || !st.IsDir() {
			return nil, fmt.Errorf("no records for %q in %s", n, o.recordsDir)
		}
		if !seen[lex] {
			seen[lex] = true
			out = append(out, lex)
		}
	}
	sort.Strings(out)
	return out, nil
}

func checkDeclared(o options, lexicons []string) error {
	if o.allowUndecl {
		return nil
	}
	var doc struct {
		ID   string `json:"id"`
		Defs struct {
			Main struct {
				Collections []string `json:"collections"`
			} `json:"main"`
		} `json:"defs"`
	}
	data, err := os.ReadFile(o.spaceLexicon)
	if err != nil {
		return err
	}
	if err := json.Unmarshal(data, &doc); err != nil {
		return fmt.Errorf("%s: %w", o.spaceLexicon, err)
	}
	if doc.ID != o.spaceType {
		return fmt.Errorf("%s declares %s, not -space-type %s", o.spaceLexicon, doc.ID, o.spaceType)
	}
	var missing []string
	for _, lex := range lexicons {
		if !slices.Contains(doc.Defs.Main.Collections, o.prefix+lex) {
			missing = append(missing, o.prefix+lex)
		}
	}
	if len(missing) > 0 {
		return fmt.Errorf("not declared in %s: %s (add them, or use -allow-undeclared)", o.spaceLexicon, strings.Join(missing, ", "))
	}
	return nil
}

func loadRecords(dir, collection string) (map[string]json.RawMessage, error) {
	files, err := filepath.Glob(filepath.Join(dir, "*.json"))
	if err != nil {
		return nil, err
	}
	out := map[string]json.RawMessage{}
	for _, f := range files {
		rkey := strings.TrimSuffix(filepath.Base(f), ".json")
		if _, err := syntax.ParseRecordKey(rkey); err != nil {
			return nil, fmt.Errorf("%s: %w", f, err)
		}
		data, err := os.ReadFile(f)
		if err != nil {
			return nil, err
		}
		var head struct {
			Type string `json:"$type"`
		}
		if err := json.Unmarshal(data, &head); err != nil {
			return nil, fmt.Errorf("%s: %w", f, err)
		}
		if head.Type != collection {
			return nil, fmt.Errorf("%s: $type %q, expected %q", f, head.Type, collection)
		}
		out[rkey] = json.RawMessage(data)
	}
	return out, nil
}

func login(ctx context.Context, o options) (*atclient.APIClient, error) {
	if o.pdsHost != "" {
		return atclient.LoginWithPasswordHost(ctx, o.pdsHost, o.username, o.password, "", nil)
	}
	id, err := syntax.ParseAtIdentifier(o.username)
	if err != nil {
		return nil, err
	}
	return atclient.LoginWithPassword(ctx, identity.DefaultDirectory(), id, o.password, "", nil)
}

type memberPolicy struct {
	Type           string   `json:"$type"`
	PublicRead     *bool    `json:"publicRead,omitempty"`
	PublicWrite    *bool    `json:"publicWrite,omitempty"`
	AllowedApps    []string `json:"allowedApps,omitempty"`
	PublishPolicy  *bool    `json:"publishPolicy,omitempty"`
	PublishMembers *bool    `json:"publishMembers,omitempty"`
}

const memberPolicyType = "com.atproto.memberspace.policy"

// ensureSpace makes sure the space exists with a public-read member space
// policy. It reports whether the space existed before (in a dry run a missing
// space is not created).
func ensureSpace(ctx context.Context, c *atclient.APIClient, o options, space string) (bool, error) {
	var got struct {
		Policy memberPolicy `json:"policy"`
	}
	err := c.Get(ctx, "com.atproto.space.getSpace", map[string]any{"space": space}, &got)
	if isAPIError(err, "SpaceNotFound") {
		if o.dryRun {
			fmt.Println("space does not exist; would create it as a public-read member space")
			return false, nil
		}
		t := true
		body := map[string]any{
			"spaceType": o.spaceType,
			"skey":      o.skey,
			"policy":    memberPolicy{Type: memberPolicyType, PublicRead: &t},
		}
		err := c.Post(ctx, "com.atproto.space.createSpace", body, nil)
		if isAPIError(err, "SpaceAlreadyExists") {
			return true, nil
		}
		if err != nil {
			return false, fmt.Errorf("createSpace: %w", err)
		}
		fmt.Println("created space as a public-read member space")
		return false, nil
	}
	if err != nil {
		return false, fmt.Errorf("getSpace: %w", err)
	}

	p := got.Policy
	if p.Type == memberPolicyType && p.PublicRead != nil && *p.PublicRead && len(p.AllowedApps) == 0 {
		return true, nil
	}
	desc := fmt.Sprintf("policy %s", p.Type)
	if p.Type == memberPolicyType {
		desc = fmt.Sprintf("member space policy without public read (publicRead=%v, allowedApps=%v)", p.PublicRead != nil && *p.PublicRead, p.AllowedApps)
	}
	if !o.updatePolicy {
		return true, fmt.Errorf("space exists with %s; use -update-policy to make it public-read", desc)
	}
	if p.Type != memberPolicyType {
		p = memberPolicy{Type: memberPolicyType}
	}
	t := true
	p.PublicRead, p.AllowedApps = &t, nil
	if o.dryRun {
		fmt.Printf("space has %s; would update it to public read\n", desc)
		return true, nil
	}
	if err := c.Post(ctx, "com.atproto.space.updateSpace", map[string]any{"space": space, "policy": p}, nil); err != nil {
		return true, fmt.Errorf("updateSpace: %w", err)
	}
	fmt.Printf("updated space policy (was %s) to public read\n", desc)
	return true, nil
}

// listRecords lists the account's records in the space, for the given
// collections or, when collections is nil, for all of them.
func listRecords(ctx context.Context, c *atclient.APIClient, space, repo string, collections []string) (records, error) {
	out := records{}
	if collections == nil {
		collections = []string{""}
	}
	for _, coll := range collections {
		cursor := ""
		for {
			params := map[string]any{"space": space, "repo": repo, "limit": 1000}
			if coll != "" {
				params["collection"] = coll
			}
			if cursor != "" {
				params["cursor"] = cursor
			}
			var page struct {
				Cursor  string `json:"cursor"`
				Records []struct {
					Collection string          `json:"collection"`
					Rkey       string          `json:"rkey"`
					Value      json.RawMessage `json:"value"`
				} `json:"records"`
			}
			if err := withRetry(ctx, func() error {
				return c.Get(ctx, "com.atproto.space.listRecords", params, &page)
			}); err != nil {
				if isAPIError(err, "SpaceNotFound") {
					return out, nil
				}
				return nil, err
			}
			for _, r := range page.Records {
				if r.Collection == "" {
					r.Collection = coll
				}
				if out[r.Collection] == nil {
					out[r.Collection] = map[string]json.RawMessage{}
				}
				out[r.Collection][r.Rkey] = r.Value
			}
			if page.Cursor == "" || len(page.Records) == 0 {
				break
			}
			cursor = page.Cursor
		}
	}
	return out, nil
}

func isAPIError(err error, name string) bool {
	var ae *atclient.APIError
	return errors.As(err, &ae) && ae.Name == name
}

// withRetry retries rate-limited and server errors with exponential backoff.
func withRetry(ctx context.Context, f func() error) error {
	delay := 2 * time.Second
	for attempt := 1; ; attempt++ {
		err := f()
		var ae *atclient.APIError
		if err == nil || attempt == 6 || !errors.As(err, &ae) || (ae.StatusCode != 429 && ae.StatusCode < 500) {
			return err
		}
		fmt.Fprintf(os.Stderr, "  %v; retrying in %s\n", err, delay)
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(delay):
		}
		delay *= 2
	}
}

func sameJSON(a, b json.RawMessage) bool {
	var x, y any
	if json.Unmarshal(a, &x) != nil || json.Unmarshal(b, &y) != nil {
		return false
	}
	return reflect.DeepEqual(x, y)
}

func sortedKeys[V any](m map[string]V) []string {
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	return keys
}
