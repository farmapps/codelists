import { Routes } from '@angular/router';
import { Collections } from './pages/collections';
import { RecordEditor } from './pages/record-editor';
import { RecordList } from './pages/record-list';
import { SettingsPage } from './pages/settings-page';

export const routes: Routes = [
  { path: '', component: Collections, title: 'Code lists' },
  { path: 'settings', component: SettingsPage, title: 'Login and data source' },
  { path: 'c/:collection', component: RecordList, title: 'Code list' },
  { path: 'c/:collection/:rkey', component: RecordEditor, title: 'Code' },
  { path: '**', redirectTo: '' },
];
