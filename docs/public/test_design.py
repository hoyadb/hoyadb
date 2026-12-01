"""TC-0045: navigation orientation and documentation design contrast."""
import json
import re
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import build
import verify


class Links(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.links = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.links.append(dict(attrs))


def contrast(first, second):
    def luminance(color):
        values = [int(color[n:n+2], 16)/255 for n in (1, 3, 5)]
        linear = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in values]
        return sum(v*w for v, w in zip(linear, (.2126, .7152, .0722)))
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high+.05)/(low+.05)


class DesignTests(unittest.TestCase):
    def test_verification_binds_the_shipped_logo(self):
        self.assertIn('docs/public/assets/hoyadb-mark.svg', verify.source_hashes())

    def test_validated_identity_uses_dark_surfaces_and_accessible_gradient(self):
        tokens = json.loads((build.REPO/'docs/design/ux/tokens/TOK-0001-documentation.tokens.json').read_text())
        colors = tokens['color']
        self.assertEqual(colors['surface']['page']['$value'], '#0b0d12')
        self.assertEqual(colors['brand']['mint']['$value'], '#9af5bd')
        self.assertEqual(colors['brand']['turquoise']['$value'], '#39e0c3')
        self.assertEqual(colors['brand']['cyan']['$value'], '#40afff')
        foreground = colors['accent']['on-accent']['$value']
        stops = [colors['brand'][name]['$value'] for name in ['mint', 'turquoise', 'cyan']]
        for start, end in zip(stops, stops[1:]):
            for step in range(101):
                rgb = [round(int(start[n:n+2], 16)*(1-step/100) + int(end[n:n+2], 16)*step/100)
                       for n in (1, 3, 5)]
                background = '#'+''.join(f'{value:02x}' for value in rgb)
                self.assertGreaterEqual(contrast(foreground, background), 4.5)

    def test_local_logo_is_scalable_and_brand_name_is_readable_without_images(self):
        root = ET.parse(build.HERE/'assets/hoyadb-mark.svg').getroot()
        ns = {'svg': 'http://www.w3.org/2000/svg'}
        self.assertIn('viewBox', root.attrib)
        self.assertEqual([s.attrib['stop-color'] for s in root.findall('.//svg:stop', ns)],
                         ['#9af5bd', '#39e0c3', '#40afff'])
        self.assertIsNone(root.find('.//svg:script', ns))
        for node in root.iter():
            self.assertFalse(any(key.endswith('href') for key in node.attrib))
        brand = build.brand()
        self.assertEqual(Links(brand).links[0]['href'], 'index.html')
        self.assertIn('hoyadb', re.sub('<[^>]+>', '', brand))
        self.assertIn('alt=""', brand)
        self.assertIn('src="assets/hoyadb-mark.svg"', brand)

    def test_shared_stylesheet_tokens_match_the_design_contract(self):
        tokens = json.loads((build.REPO/'docs/design/ux/tokens/TOK-0001-documentation.tokens.json').read_text())
        css = (build.HERE/'assets/style.css').read_text()
        variables = dict(re.findall(r'(--[\w-]+)\s*:\s*([^;}]+)', css))
        for variable, path in {
            '--ink': ('color', 'text', 'default'),
            '--muted': ('color', 'text', 'muted'),
            '--accent': ('color', 'accent', 'default'),
            '--accent-hover': ('color', 'accent', 'hover'),
            '--on-accent': ('color', 'accent', 'on-accent'),
            '--paper': ('color', 'surface', 'page'),
            '--soft': ('color', 'surface', 'subtle'),
            '--line': ('color', 'border', 'subtle'),
            '--control': ('color', 'border', 'control'),
            '--radius': ('radius', 'large'),
            '--brand-mint': ('color', 'brand', 'mint'),
            '--brand-turquoise': ('color', 'brand', 'turquoise'),
            '--brand-cyan': ('color', 'brand', 'cyan'),
            '--focus': ('color', 'focus', 'ring'),
            '--code': ('color', 'code', 'background'),
            '--intro-padding': ('space', 'intro-padding'),
        }.items():
            token = tokens
            for key in path:
                token = token[key]
            with self.subTest(variable=variable):
                expected = token['$value']
                if expected == '#ffffff':
                    expected = '#fff'
                self.assertEqual(variables[variable], expected)

    def test_navigation_identifies_only_the_current_page_and_preserves_order(self):
        pages = json.loads((build.HERE/'site.json').read_text())
        for page in pages:
            with self.subTest(page=page['slug']):
                links = Links(build.navigation(pages, page['slug'])).links
                current = [link for link in links if 'aria-current' in link]
                self.assertEqual(current, [{'href': page['slug']+'.html', 'aria-current': 'page'}])
                expected = [p['slug']+'.html' for group in dict.fromkeys(p['group'] for p in pages)
                            for p in pages if p['group'] == group]
                self.assertEqual([link['href'] for link in links], expected)

    def test_navigation_escapes_titles_and_group_labels(self):
        result = build.navigation([{'slug': 'index', 'group': '<Start>', 'title': 'A & B'}], 'index')
        self.assertIn('&lt;Start&gt;', result)
        self.assertIn('A &amp; B', result)
        self.assertNotIn('<Start>', result)

    def test_text_and_search_boundary_contrast_on_documentation_surfaces(self):
        colors = json.loads((build.REPO/'docs/design/ux/tokens/TOK-0001-documentation.tokens.json').read_text())['color']
        for surface in ['page', 'subtle']:
            background = colors['surface'][surface]['$value']
            for group, name in [('text', 'default'), ('text', 'muted'), ('accent', 'default'), ('accent', 'hover')]:
                with self.subTest(surface=surface, text=name):
                    self.assertGreaterEqual(contrast(colors[group][name]['$value'], background), 4.5)
            for group, name in [('border', 'control'), ('focus', 'ring')]:
                with self.subTest(surface=surface, control=name):
                    self.assertGreaterEqual(contrast(colors[group][name]['$value'], background), 3)


if __name__ == '__main__':
    unittest.main()
