"""Publication times must survive browsing and must never be invented."""

from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ProjectUpdateTimeTest(unittest.TestCase):

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to run frontend behavior")
    def test_frontend_preserves_publication_time_and_leaves_missing_time_empty(self):
        script = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert/strict');
const source = fs.readFileSync('public/js/detail.js', 'utf8');
const api = fs.readFileSync('public/js/api.js', 'utf8');
const context = {
  tr: text => text,
  asArray: value => Array.isArray(value) ? value : [],
  cleanText: value => String(value || '').trim(),
  firstFilled: (...values) => values.find(value => value != null && String(value).trim()) || '',
  normalizeImages: () => [], normalizeVideos: () => [],
  safeDetailUrl: () => null, metricValue: () => null,
};
vm.createContext(context);
vm.runInContext(api.slice(api.indexOf('const SITE_TIME_ZONE'), api.indexOf('async function request(')), context);
vm.runInContext(source.slice(source.indexOf('function normalizeUpdates('), source.indexOf('function renderMediaImages(')), context);
const project = {createdAt: '2026-01-01', updatedAt: '2026-09-28', updates: [
  {content: 'Published', createdAt: '2026-06-06T12:00:00Z', updatedAt: '2026-09-28'},
  {content: 'Legacy', updatedAt: '2026-09-28'}, 'Old text'
]};
let result = context.normalizeUpdates(project);
assert.equal(result.find(item => item.content === 'Published').date, '2026-06-06T12:00:00Z');
assert.equal(result.find(item => item.content === 'Legacy').date, '');
assert.equal(result.find(item => item.content === 'Old text').date, '');
project.updatedAt = '2026-10-01';
assert.equal(JSON.stringify(context.normalizeUpdates(project)), JSON.stringify(result));
"""
        subprocess.run([shutil.which("node"), "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
