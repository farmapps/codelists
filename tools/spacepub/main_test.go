package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"

	"github.com/bluesky-social/indigo/atproto/atdata"
	"github.com/bluesky-social/indigo/atproto/spaces/lthash"
	"github.com/bluesky-social/indigo/dasl/star"
)

const testDID = "did:plc:testaccount0000000000000"

// fakePDS implements the handful of space endpoints spacepub uses.
type fakePDS struct {
	mu      sync.Mutex
	policy  map[string]any // nil: space does not exist
	records records
	writes  int    // records written with applyWrites
	imports int    // importRepo calls
	space   string // the space last asked about
}

func (f *fakePDS) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	f.mu.Lock()
	defer f.mu.Unlock()
	reply := func(code int, v any) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(code)
		json.NewEncoder(w).Encode(v)
	}
	fail := func(code int, name, msg string) { reply(code, map[string]string{"error": name, "message": msg}) }
	var body map[string]json.RawMessage
	if r.Method == http.MethodPost && r.Header.Get("Content-Type") == "application/json" {
		json.NewDecoder(r.Body).Decode(&body)
	}
	switch r.URL.Path {
	case "/xrpc/com.atproto.server.createSession":
		reply(200, map[string]string{"did": testDID, "handle": "test.example", "accessJwt": "a", "refreshJwt": "r"})
	case "/xrpc/com.atproto.space.getSpace":
		f.space = r.URL.Query().Get("space")
		if f.policy == nil {
			fail(400, "SpaceNotFound", "")
			return
		}
		reply(200, map[string]any{"space": r.URL.Query().Get("space"), "policy": f.policy})
	case "/xrpc/com.atproto.space.createSpace":
		if f.policy != nil {
			fail(400, "SpaceAlreadyExists", "")
			return
		}
		json.Unmarshal(body["policy"], &f.policy)
		f.records["com.atproto.space.policy"] = map[string]json.RawMessage{"self": json.RawMessage(`{"$type":"com.atproto.space.policy"}`)}
		reply(200, map[string]string{"space": "x"})
	case "/xrpc/com.atproto.space.updateSpace":
		json.Unmarshal(body["policy"], &f.policy)
		reply(200, map[string]string{})
	case "/xrpc/com.atproto.space.listRecords":
		if f.policy == nil {
			fail(400, "SpaceNotFound", "")
			return
		}
		var recs []map[string]any
		for coll, byKey := range f.records {
			if q := r.URL.Query().Get("collection"); q != "" && q != coll {
				continue
			}
			for rkey, v := range byKey {
				recs = append(recs, map[string]any{"collection": coll, "rkey": rkey, "value": v})
			}
		}
		reply(200, map[string]any{"records": recs})
	case "/xrpc/com.atproto.space.applyWrites":
		var writes []struct {
			Type       string          `json:"$type"`
			Collection string          `json:"collection"`
			Rkey       string          `json:"rkey"`
			Value      json.RawMessage `json:"value"`
		}
		json.Unmarshal(body["writes"], &writes)
		for _, wr := range writes {
			if f.records[wr.Collection] == nil {
				f.records[wr.Collection] = map[string]json.RawMessage{}
			}
			switch wr.Type {
			case "com.atproto.space.applyWrites#delete":
				delete(f.records[wr.Collection], wr.Rkey)
			default:
				f.records[wr.Collection][wr.Rkey] = wr.Value
			}
			f.writes++
		}
		reply(200, map[string]any{})
	case "/xrpc/com.atproto.space.importRepo":
		if r.Header.Get("Content-Type") != star.MediaType {
			fail(400, "InvalidRequest", "content type "+r.Header.Get("Content-Type"))
			return
		}
		imported, err := readRepoStar(r.Body)
		if err != nil {
			fail(400, "InvalidRepoFile", err.Error())
			return
		}
		// An import replaces the repo, except the published configuration.
		keep := f.records["com.atproto.space.policy"]
		f.records = imported
		f.records["com.atproto.space.policy"] = keep
		f.imports++
		reply(200, map[string]any{})
	default:
		fail(404, "MethodNotImplemented", "")
	}
}

// readRepoStar checks an archive the way the reference PDS does: metadata
// shape, strict key order, record CBOR, and the LtHash digest.
func readRepoStar(rd io.Reader) (records, error) {
	sr := star.NewReader(rd)
	var meta struct {
		Type  string `cbor:"$type"`
		Ver   int64  `cbor:"ver"`
		Repo  string `cbor:"repo"`
		Space string `cbor:"space"`
		Rev   string `cbor:"rev"`
		Data  []byte `cbor:"data"`
	}
	if err := sr.UnmarshalMeta(&meta); err != nil {
		return nil, err
	}
	if meta.Type != "atproto-space-repo" || meta.Ver != 1 || meta.Repo != testDID || meta.Rev == "" || !strings.HasPrefix(meta.Space, "at:space/"+testDID+"/") {
		return nil, fmt.Errorf("bad meta %+v", meta)
	}
	out := records{}
	set := lthash.New()
	prev := ""
	for sr.Scan() {
		key := string(sr.Key())
		if prev != "" && key <= prev {
			return nil, fmt.Errorf("records out of order at %s", key)
		}
		prev = key
		coll, rkey, ok := strings.Cut(key, "/")
		if !ok || strings.Contains(rkey, "/") {
			return nil, fmt.Errorf("bad key %s", key)
		}
		val := bytes.Clone(sr.Value())
		obj, err := atdata.UnmarshalCBOR(val)
		if err != nil {
			return nil, fmt.Errorf("%s: %w", key, err)
		}
		c, _ := cidBuilder.Sum(val)
		set.Add([]byte(key + "/" + c.String()))
		js, _ := json.Marshal(obj)
		if out[coll] == nil {
			out[coll] = map[string]json.RawMessage{}
		}
		out[coll][rkey] = js
	}
	if err := sr.Err(); err != nil {
		return nil, err
	}
	if sum := set.Sum256(); !bytes.Equal(sum[:], meta.Data) {
		return nil, fmt.Errorf("records do not match the commit data")
	}
	return out, nil
}

func TestPublish(t *testing.T) {
	for _, method := range []string{"import", "writes"} {
		t.Run(method, func(t *testing.T) { testPublish(t, method) })
	}
}

func testPublish(t *testing.T, method string) {
	dir := t.TempDir()
	write := func(p, s string) {
		t.Helper()
		os.MkdirAll(filepath.Dir(filepath.Join(dir, p)), 0o755)
		if err := os.WriteFile(filepath.Join(dir, p), []byte(s), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	write("codelists.json", `{"lists":{"CL363":{"lexicon":"nutrient"}},"skip":{"CL264":{"reason":"mapping"}}}`)
	write("space.json", `{"id":"nl.agroconnect.codelist.space","defs":{"main":{"collections":["nl.agroconnect.codelist.nutrient"]}}}`)
	write("records/nutrient/1.json", `{"$type":"nl.agroconnect.codelist.nutrient","listEntry":{"entryId":"1"}}`)
	write("records/nutrient/2.json", `{"$type":"nl.agroconnect.codelist.nutrient","listEntry":{"entryId":"2"}}`)

	pds := &fakePDS{records: records{}}
	srv := httptest.NewServer(pds)
	defer srv.Close()

	o := options{
		username: "test.example", password: "pw", pdsHost: srv.URL,
		spaceType: "nl.agroconnect.codelist.space", skey: "min", method: method,
		recordsDir: filepath.Join(dir, "records"), configPath: filepath.Join(dir, "codelists.json"),
		spaceLexicon: filepath.Join(dir, "space.json"), batch: 1,
	}
	ctx := context.Background()
	coll := "nl.agroconnect.codelist.nutrient"
	calls := func() int { return pds.writes + pds.imports }

	// Dry run creates nothing.
	dry := o
	dry.dryRun = true
	if err := run(ctx, dry, []string{"CL363", "CL264"}); err != nil {
		t.Fatal(err)
	}
	if pds.policy != nil || calls() != 0 {
		t.Fatalf("dry run wrote: policy=%v calls=%d", pds.policy, calls())
	}

	// First run creates the space with public read and both records.
	if err := run(ctx, o, []string{"CL363"}); err != nil {
		t.Fatal(err)
	}
	if pds.policy["$type"] != memberPolicyType || pds.policy["publicRead"] != true {
		t.Fatalf("policy = %v", pds.policy)
	}
	if len(pds.records[coll]) != 2 {
		t.Fatalf("records = %d", len(pds.records[coll]))
	}

	// Records of other collections already in the space are kept.
	pds.records["nl.agroconnect.codelist.other"] = map[string]json.RawMessage{"x": json.RawMessage(`{"$type":"nl.agroconnect.codelist.other","n":1}`)}

	// A second run writes nothing.
	before := calls()
	if err := run(ctx, o, []string{"nutrient"}); err != nil {
		t.Fatal(err)
	}
	if calls() != before {
		t.Fatalf("unchanged run wrote")
	}

	// A changed record is updated; a removed one is only deleted with -prune.
	write("records/nutrient/1.json", `{"$type":"nl.agroconnect.codelist.nutrient","listEntry":{"entryId":"1","name":"N"}}`)
	os.Remove(filepath.Join(dir, "records/nutrient/2.json"))
	if err := run(ctx, o, []string{"CL363"}); err != nil {
		t.Fatal(err)
	}
	if len(pds.records[coll]) != 2 || !sameJSON(pds.records[coll]["1"], json.RawMessage(`{"$type":"nl.agroconnect.codelist.nutrient","listEntry":{"entryId":"1","name":"N"}}`)) {
		t.Fatalf("after update: %s", pds.records[coll])
	}
	o.prune = true
	if err := run(ctx, o, []string{"CL363"}); err != nil {
		t.Fatal(err)
	}
	if _, ok := pds.records[coll]["2"]; ok || len(pds.records[coll]) != 1 {
		t.Fatalf("prune left %v", pds.records[coll])
	}
	if len(pds.records["nl.agroconnect.codelist.other"]) != 1 {
		t.Fatalf("other collection lost: %v", pds.records)
	}
	if method == "import" && pds.writes != 0 {
		t.Fatalf("import method used applyWrites")
	}
	if method == "writes" && pds.imports != 0 {
		t.Fatalf("writes method used importRepo")
	}

	// An existing space without public read is refused unless -update-policy.
	pds.policy = map[string]any{"$type": memberPolicyType}
	if err := run(ctx, o, []string{"CL363"}); err == nil {
		t.Fatal("expected error for private space")
	}
	o.updatePolicy = true
	if err := run(ctx, o, []string{"CL363"}); err != nil {
		t.Fatal(err)
	}
	if pds.policy["publicRead"] != true {
		t.Fatalf("policy not updated: %v", pds.policy)
	}

	// Undeclared collections are refused.
	write("records/unit/x.json", `{"$type":"nl.agroconnect.codelist.unit"}`)
	if err := run(ctx, o, []string{"unit"}); err == nil {
		t.Fatal("expected error for undeclared collection")
	}
}

// The real min set must encode into an archive the reference checks accept.
// Another family of code lists in the same structure: the collections and the
// default space type follow -prefix.
func TestPublishOtherPrefix(t *testing.T) {
	dir := t.TempDir()
	write := func(p, s string) {
		t.Helper()
		os.MkdirAll(filepath.Dir(filepath.Join(dir, p)), 0o755)
		if err := os.WriteFile(filepath.Join(dir, p), []byte(s), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	write("space.json", `{"id":"org.farmapps.codelists.space","defs":{"main":{"collections":["org.farmapps.codelists.ctgbProduct"]}}}`)
	write("records/ctgbProduct/11297.json", `{"$type":"org.farmapps.codelists.ctgbProduct","listEntry":{"entryId":"11297"},"category":"PPP"}`)
	pds := &fakePDS{records: records{}}
	srv := httptest.NewServer(pds)
	defer srv.Close()
	o := options{
		username: "test.example", password: "pw", pdsHost: srv.URL, prefix: "org.farmapps.codelists", skey: "main", method: "import",
		recordsDir: filepath.Join(dir, "records"), configPath: filepath.Join(dir, "none.json"), spaceLexicon: filepath.Join(dir, "space.json"), batch: 1,
	}
	write("none.json", `{"lists":{}}`)
	if err := run(context.Background(), o, []string{"org.farmapps.codelists.ctgbProduct"}); err != nil {
		t.Fatal(err)
	}
	if want := "at:space/" + testDID + "/org.farmapps.codelists.space/main"; pds.space != want {
		t.Fatalf("space = %q, want %q", pds.space, want)
	}
	if len(pds.records["org.farmapps.codelists.ctgbProduct"]) != 1 {
		t.Fatalf("records = %v", pds.records)
	}
	// A collection the space doesn't declare is refused.
	write("records/other/1.json", `{"$type":"org.farmapps.codelists.other","listEntry":{"entryId":"1"}}`)
	if err := run(context.Background(), o, []string{"other"}); err == nil || !strings.Contains(err.Error(), "org.farmapps.codelists.other") {
		t.Fatalf("undeclared collection: %v", err)
	}
}

func TestBuildRepoStarRealRecords(t *testing.T) {
	root := "../.."
	want := records{}
	for _, lex := range []string{"nutrient", "unit", "cropType"} {
		recs, err := loadRecords(filepath.Join(root, "records", lex), defaultPrefix+lex)
		if err != nil {
			t.Fatal(err)
		}
		want[defaultPrefix+lex] = recs
	}
	archive, err := buildRepoStar(testDID, "at:space/"+testDID+"/nl.agroconnect.codelist.space/min", want)
	if err != nil {
		t.Fatal(err)
	}
	got, err := readRepoStar(bytes.NewReader(archive))
	if err != nil {
		t.Fatal(err)
	}
	for coll, recs := range want {
		for rkey, v := range recs {
			if !sameJSON(got[coll][rkey], v) {
				t.Fatalf("%s/%s round trip: %s != %s", coll, rkey, got[coll][rkey], v)
			}
		}
	}
}
