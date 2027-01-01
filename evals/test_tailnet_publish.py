"""Exercise publication boundaries without changing the real Tailscale daemon."""
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import subprocess
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('publisher', Path(__file__).resolve().parents[1] / 'plugins/tailnet-publish/skills/tailnet-publish/scripts/publish.py')
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class PublishingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.html = self.root / 'document.html'
        self.html.write_text('<!doctype html><title>Test</title>selected document')
        self.host = 'test.example.ts.net'
        self.route = '/docs/test-document'
        self.config = {'TCP': {'443': {'HTTPS': True}}, 'Web': {
            self.host + ':443': {'Handlers': {'/': {'Proxy': 'http://127.0.0.1:8080'},
                                             '/other': {'Proxy': 'http://127.0.0.1:8081'}}}}}
        self.args = SimpleNamespace(action='publish', html=str(self.html), slug='test-document',
                                    asset=[], server_port=8082, tailscale='tailscale', curl='curl', node='node')
        self.calls = []
        self.bad_http = False
        self.nav = None
        self.patcher = patch.object(publisher, 'run', self.fake_run)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        server_patch = patch.object(publisher, 'ensure_server')
        server_patch.start()
        self.addCleanup(server_patch.stop)

    def fake_run(self, argv):
        self.calls.append(argv)
        if argv[0] == 'node':
            return subprocess.run(argv, capture_output=True, check=True).stdout
        if argv[0] == 'curl' and argv[-1].endswith('/nav.js'):
            if self.nav is None:
                raise subprocess.CalledProcessError(22, argv)
            return self.nav
        if argv[0] == 'curl':
            if self.bad_http:
                return b'wrong document'
            backend = self.config['Web'][self.host + ':443']['Handlers'][self.route]['Proxy']
            folder = self.root / 'published/public' / backend.split(':8082/')[1]
            resource = 'source.md' if argv[-1].endswith('/source.md') else 'index.html'
            return (Path(folder) / resource).read_bytes()
        if argv[1:] == ['status', '--json']:
            return json.dumps({'BackendState': 'Running', 'Self': {
                'DNSName': self.host + '.', 'TailscaleIPs': ['100.64.1.1']}}).encode()
        if argv[1:] == ['serve', 'status', '--json']:
            return json.dumps(self.config).encode()
        site = self.host + ':443'
        if argv[-1] == 'off':
            handlers = self.config['Web'][site]['Handlers']
            handlers.pop(self.route, None)
            if not handlers:
                del self.config['Web'][site]
                del self.config['TCP']['443']
            for key in ('Web', 'TCP'):
                if not self.config[key]:
                    del self.config[key]
        else:
            self.config.setdefault('TCP', {})['443'] = {'HTTPS': True}
            handlers = self.config.setdefault('Web', {}).setdefault(site, {}).setdefault('Handlers', {})
            handlers.pop(self.route + '/', None)
            handlers[self.route] = {'Proxy': argv[-1]}
        return b''

    def perform(self):
        with contextlib.redirect_stdout(io.StringIO()):
            publisher.perform(self.args, self.root / 'published')

    def test_publish_preserves_routes_and_copies_only_selected_document(self):
        before = copy.deepcopy(self.config)
        (self.root / 'private.txt').write_text('not for publication')
        self.perform()
        self.assertEqual(publisher.unaffected(before, self.host, self.route),
                         publisher.unaffected(self.config, self.host, self.route))
        backend = self.config['Web'][self.host + ':443']['Handlers'][self.route]['Proxy']
        snapshot = self.root / 'published/public' / backend.split(':8082/')[1]
        self.assertEqual([p.name for p in snapshot.iterdir()], ['index.html'])
        self.assertTrue(any('--resolve' in call for call in self.calls))

    def published(self):
        record = json.loads((self.root / 'published/test-document/publication.json').read_text())
        return (Path(record['snapshot']) / 'index.html').read_text()

    def test_page_gets_the_navigation_only_where_the_host_has_one(self):
        line = '<script src="/nav.js"></script>'
        page = self.html.read_text()
        for nav, expected in ((None, page), (b'another script', page),
                              (b'"tailnet-nav"', page + line)):
            with self.subTest(nav=nav):
                self.nav = nav
                self.perform()
                self.assertEqual(self.published(), expected)
        start, script = '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">', '<script>let t = "<head>"</script>'
        for source, expected in ((script, script + line), (start + script, start + line + script),
                                 (f'<title>Own</title>{line}', None), ('<script src="/nav.js" defer></script>', None)):
            with self.subTest(source=source):
                self.html.write_text(source)
                self.perform()
                self.assertEqual(self.published(), expected or source)
        self.assertEqual(self.html.read_text(), source)

    def test_markdown_controls_stay_below_the_navigation(self):
        source = self.root / 'notes.md'
        source.write_text('# Test')
        self.args.html = str(source)
        self.nav = b'"tailnet-nav"'
        self.perform()
        self.assertTrue(self.published().startswith('<!doctype html><html lang="en"><head><meta charset="utf-8"><script src="/nav.js"></script>'))
        self.assertEqual(self.published().count('top:calc(var(--tailnet-nav,0px)'), 2)
        self.assertIn('inset:var(--tailnet-nav,0px) 0 0', self.published())

    def test_collision_refused_without_mutation(self):
        self.config['Web'][self.host + ':443']['Handlers'][self.route] = {'Proxy': 'http://other'}
        before = copy.deepcopy(self.config)
        with self.assertRaisesRegex(RuntimeError, 'collision'):
            self.perform()
        self.assertEqual(before, self.config)

    def test_slash_spelling_of_the_route_is_a_collision(self):
        self.config['Web'][self.host + ':443']['Handlers'][self.route + '/'] = {'Proxy': 'http://other'}
        before = copy.deepcopy(self.config)
        with self.assertRaisesRegex(RuntimeError, 'collision'):
            self.perform()
        self.assertEqual(before, self.config)

    def test_first_publish_and_last_remove_without_an_https_listener(self):
        for start in ({}, {'TCP': {'8443': {'HTTPS': True}}, 'Web': {
                self.host + ':8443': {'Handlers': {'/': {'Proxy': 'http://127.0.0.1:9000'}}}}}):
            with self.subTest(start=start):
                self.config = copy.deepcopy(start)
                self.args.action = 'publish'
                self.perform()
                self.assertIn(self.route, self.config['Web'][self.host + ':443']['Handlers'])
                self.args.action = 'remove'
                self.perform()
                self.assertEqual(self.config, start)

    def test_unrelated_listener_changes_are_still_seen(self):
        site = self.host + ':443'
        base = {'TCP': {'443': {'HTTPS': True}}, 'Web': {site: {'Handlers': {self.route: {'Proxy': 'x'}}}}}
        for other in ({'443': {'TCPForward': '127.0.0.1:22'}}, {'8443': {'HTTPS': True}}):
            with self.subTest(other=other):
                self.assertNotEqual(publisher.unaffected({'TCP': other}, self.host, self.route),
                                    publisher.unaffected(base, self.host, self.route))

    def test_funnel_refused_without_mutation(self):
        self.config['AllowFunnel'] = {self.host + ':443': True}
        before = copy.deepcopy(self.config)
        with self.assertRaisesRegex(RuntimeError, 'Funnel'):
            self.perform()
        self.assertEqual(before, self.config)

    def test_failed_first_publish_removes_only_its_route(self):
        before = copy.deepcopy(self.config)
        self.bad_http = True
        with self.assertRaisesRegex(RuntimeError, 'does not match'):
            self.perform()
        self.assertEqual(before, self.config)

    def test_failed_update_restores_previous_snapshot(self):
        self.perform()
        before = copy.deepcopy(self.config)
        self.html.write_text('<html>new version</html>')
        self.bad_http = True
        with self.assertRaises(RuntimeError):
            self.perform()
        self.assertEqual(before, self.config)

    def test_status_detects_changed_response(self):
        self.perform()
        self.args.action = 'status'
        self.perform()
        self.bad_http = True
        with self.assertRaises(RuntimeError):
            self.perform()

    def test_remove_keeps_other_routes_and_snapshots(self):
        before = copy.deepcopy(self.config)
        self.perform()
        self.args.action = 'remove'
        self.perform()
        self.assertEqual(before, self.config)
        self.assertTrue(list(self.root.glob('published/public/test-document/*/index.html')))

    def test_asset_traversal_refused(self):
        self.args.asset = ['../private.txt']
        with self.assertRaisesRegex(RuntimeError, 'traversal'):
            self.perform()
        self.assertNotIn(self.route, self.config['Web'][self.host + ':443']['Handlers'])

    def test_markdown_rendering_raw_source_and_assets(self):
        source = self.root / 'notes.md'
        content = '# Notes café\n\n## Details\n\n[Details](#details)\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n```python\nprint("ok")\n```\n\n![Chart](chart.svg)\n'
        source.write_text(content, encoding='utf-8')
        (self.root / 'chart.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
        self.args.html = str(source)
        self.args.asset = ['chart.svg']
        self.perform()
        record = json.loads((self.root / 'published/test-document/publication.json').read_text())
        snapshot = Path(record['snapshot'])
        rendered = (snapshot / 'index.html').read_text()
        self.assertIn('<table>', rendered)
        self.assertIn('language-python', rendered)
        self.assertIn('id="details"', rendered)
        self.assertIn('Notes café', rendered)
        self.assertIn('id="tailnet-md-toggle"', rendered)
        self.assertIn('Copy as MD', rendered)
        self.assertNotIn('href="source.md"', rendered)
        self.assertEqual((snapshot / 'source.md').read_bytes(), source.read_bytes())
        self.assertTrue((snapshot / 'chart.svg').exists())
        self.assertEqual(record['format'], 'markdown')
        self.assertEqual(record['markdown_url'], f'https://{self.host}{self.route}/source.md')
        self.assertEqual(record['markdown_view_url'], f'https://{self.host}{self.route}/?view=md')
        self.args.action = 'status'
        self.perform()

    def test_markdown_does_not_execute_html_or_script_links(self):
        source = self.root / 'unsafe.markdown'
        source.write_text('# <img src=x onerror=alert(1)>\n\n<script>alert(1)</script>\n\n[click](javascript:alert(1))\n\n</article><script>alert(2)</script>')
        self.args.html = str(source)
        self.perform()
        record = json.loads((self.root / 'published/test-document/publication.json').read_text())
        rendered = (Path(record['snapshot']) / 'index.html').read_text()
        self.assertNotIn('<script>', rendered)
        self.assertNotIn('<img src=x', rendered)
        self.assertNotIn('href="javascript:', rendered)
        self.assertIn('&lt;script&gt;', rendered)

    def test_markdown_reserved_source_asset_refused(self):
        source = self.root / 'notes.md'
        source.write_text('# Test')
        self.args.html = str(source)
        self.args.asset = ['SOURCE.MD']
        with self.assertRaisesRegex(RuntimeError, 'generated-file'):
            self.perform()
        self.assertNotIn(self.route, self.config['Web'][self.host + ':443']['Handlers'])

    def test_markdown_raw_verification_failure_restores_old_html(self):
        self.perform()
        before = copy.deepcopy(self.config)
        record = self.root / 'published/test-document/publication.json'
        old_record = record.read_bytes()
        source = self.root / 'notes.md'
        source.write_text('# Replacement')
        self.args.html = str(source)
        original_run = self.fake_run
        def corrupt_raw(argv):
            if argv[0] == 'curl' and argv[-1].endswith('/source.md'):
                return b'corrupted raw source'
            return original_run(argv)
        with patch.object(publisher, 'run', corrupt_raw):
            with self.assertRaisesRegex(RuntimeError, 'does not match'):
                self.perform()
        self.assertEqual(self.config, before)
        self.assertEqual(record.read_bytes(), old_record)

    def test_html_companion_keeps_page_and_embeds_markdown_controls(self):
        self.html.write_text('<!doctype html><html><body><h1>Original design</h1></body></html>')
        source = self.root / 'source.md'
        source.write_text('# Markdown source\n\nExact text with café and <script>data</script>.')
        self.args.markdown_source = source
        self.perform()
        record = json.loads((self.root / 'published/test-document/publication.json').read_text())
        rendered = (Path(record['snapshot']) / 'index.html').read_text()
        self.assertIn('<h1>Original design</h1>', rendered)
        self.assertIn('id="tailnet-md-toggle"', rendered)
        self.assertIn('id="tailnet-md-copy"', rendered)
        self.assertNotIn('<script>data</script>', rendered)
        self.assertEqual((Path(record['snapshot']) / 'source.md').read_bytes(), source.read_bytes())
        self.args.action = 'status'
        self.perform()


if __name__ == '__main__':
    unittest.main()
