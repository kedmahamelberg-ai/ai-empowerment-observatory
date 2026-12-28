"""Acquisition regressions: wrong-body acceptance is worse than an honest gap."""
import copy
import io
import json
import os
import sys
import tempfile
import unittest
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
if any(importlib.util.find_spec(name) is None for name in ('bs4', 'trafilatura', 'tldextract', 'pypdf')):
    raise unittest.SkipTest('Article acquisition tests require requirements-extraction.txt; the enrichment workflow installs it and requires these tests.')
import brief_backfill_article_content as base
import brief_backfill_article_content_resumable as runner
import article_recovery_support as support
from article_recovery_formats import publisher_content, pdf_content

URL = "https://news.example.com/research/new-community-tools"
TITLE = "Researchers publish new community tools"
BODY = "\n\n".join(f"Paragraph {i}. Researchers describe how people use these tools, assess their limitations, and retain control of the decisions. " * 2 for i in range(8))


def page(body=BODY, extra="", title=TITLE):
    return f'<html><head><title>{title}</title>{extra}</head><body><article><h1>{title}</h1><div class="article-body">{body}</div></article></body></html>'


def response(raw, mime="text/html", status=200, url=URL):
    import requests
    r = requests.Response()
    r._content = raw.encode() if isinstance(raw, str) else raw
    r._content_consumed = True
    r.headers["content-type"] = mime
    r.status_code, r.url, r.encoding = status, url, None
    return r


class AcquisitionTests(unittest.TestCase):
    def test_un_news_separate_lead_is_bound_to_matching_main_body(self):
        url = "https://news.un.org/zh/story/2026/12/12345"
        lead = "Officials urged countries to protect children before releasing new tools."
        block = ('<div id="block-views-block-content-fields-block-lead">'
                 f'<div class="views-field-field-news-story-lead"><p>{lead}</p></div></div>')
        def read(prefix=block, source=url, body=BODY):
            html = (f'<main id="content"><h1>{TITLE}</h1>{prefix}'
                    f'<div id="block-views-block-content-fields-block-body">{body}</div></main>'
                    '<aside class="views-field-field-news-story-lead">Unrelated report</aside>')
            with patch.object(base.trafilatura, "extract", return_value=TITLE+"\n\n"+BODY):
                return base.choose_best_extraction(html, source)["text"]
        result = read()
        self.assertEqual(result.count(lead), 1)
        self.assertTrue(result.startswith(TITLE+"\n\n"+lead))
        self.assertNotIn("Unrelated report", result)
        for other in (read(prefix=block*2), read(source=URL), read(body="Different story"), read(prefix="")):
            self.assertNotIn(lead, other)

    def test_nested_hidden_styles_do_not_crash_or_contribute_visible_text(self):
        for style in ('display: none', 'visibility:hidden'):
            with self.subTest(style=style):
                hidden = f'<div style="{style}"><span style="color:red"><b style="font-weight:bold">Hidden advert</b></span></div>'
                html = page(extra=hidden)
                self.assertNotIn('Hidden advert', support.visible_text(html))
                result = base.extract_html_result(html, {'final_url': URL})
                self.assertEqual(result['outcome'], 'stored')
                self.assertIn('Paragraph 7', result['body_text'])
                self.assertNotIn('Hidden advert', result['body_text'])

    def test_visible_paywall_after_nested_hidden_elements_is_still_blocked(self):
        hidden = '<div style="display:none"><span style="color:red">Old widget</span></div>'
        html = page(BODY+' Subscribe to read the full article.', extra=hidden)
        self.assertEqual(base.extract_html_result(html, {'final_url': URL})['outcome'], 'blocked_paywall_or_login')

    def test_policy_failure_trace_names_the_failed_check_without_fetching_article(self):
        for failed_check in ('robots', 'tdm'):
            with self.subTest(failed_check=failed_check):
                responses = [response('', status=503)] if failed_check == 'robots' else [response('', status=404), response('', status=503)]
                with patch.object(base, 'public_url', return_value=True), patch.object(base, 'public_get', side_effect=[(r, [{'attempt': 1, 'http_status': r.status_code}], None) for r in responses]) as get, patch.object(base, 'extract_html_result') as extract:
                    result = base.fetch_and_extract(URL)
                self.assertEqual(result['outcome'], failed_check+'_unavailable')
                self.assertEqual(get.call_count, len(responses))
                extract.assert_not_called()
                trace = result['recovery_trace'][0]
                self.assertEqual(trace[failed_check+'_http_status'], 503)
                self.assertEqual(trace[failed_check+'_request_attempts'][0]['attempt'], 1)
                self.assertNotIn('body_text', result)

    def test_comment_captcha_is_not_a_page_challenge(self):
        html = page(extra='<script src="https://www.google.com/recaptcha/api.js"></script>')
        self.assertFalse(base.detect_access_challenge(html))
        self.assertFalse(base.detect_access_challenge(page(BODY + " This research tests CAPTCHA accuracy.")))

    def test_real_challenge_remains_blocked(self):
        for html in ['<title>Just a moment...</title><script src="/cdn-cgi/challenge-platform"></script>',
                     '<form id="challenge-form">Complete this verification</form>',
                     '<h1>Verify you are human</h1>']:
            self.assertTrue(base.detect_access_challenge(html))

    def test_unused_subscription_code_and_footer_are_not_paywalls(self):
        html = page(extra='<script>const widget = "subscriptionRequired meteredContent already a subscriber";</script>')
        html = html.replace('</body>', '<footer>Already a subscriber? Sign in</footer></body>')
        self.assertFalse(base.detect_paywall(html, URL))

    def test_true_paywalls_and_french_gate_remain_blocked(self):
        for gate in ('Subscribe to continue reading', 'Cet article est réservé aux abonnés', 'Connectez-vous pour lire la suite'):
            self.assertTrue(base.detect_paywall(page(gate), URL))
        data = {"@type": "NewsArticle", "url": URL, "isAccessibleForFree": False, "articleBody": BODY}
        self.assertTrue(base.detect_paywall(page(extra=f'<script type="application/ld+json">{json.dumps(data)}</script>'), URL))

    def test_related_paid_story_cannot_block_free_article(self):
        data = {"@graph": [{"@type": "NewsArticle", "url": URL, "isAccessibleForFree": True},
                            {"@type": "NewsArticle", "url": URL+"-different", "isAccessibleForFree": False}]}
        self.assertFalse(base.detect_paywall(page(extra=f'<script type="application/ld+json">{json.dumps(data)}</script>'), URL))

    def test_character_encodings_are_honoured(self):
        for encoding, text in [('gb18030', '人工智能帮助研究人员分析数据并提高能力。'*12), ('windows-1252', 'Créativité, égalité et étude à Québec. '*15), ('utf-8', '数据和研究，à Québec. '*25)]:
            raw = f'<html><head><meta charset="{encoding}"></head><body>{text}</body></html>'.encode(encoding)
            self.assertIn(text, base.decode_article_html(response(raw)))
        r = response('研究人员使用数据。'*40)
        r.encoding = 'ISO-8859-1'
        self.assertIn('研究人员', base.decode_article_html(r))

    def test_arbitrary_embedded_text_is_not_an_article(self):
        data = {"recommendations": [{"text": BODY*3}], "analytics": {"text": BODY*5}}
        html = '<script id="__NEXT_DATA__" type="application/json">'+json.dumps(data)+'</script>'
        self.assertEqual(list(support.embedded_bodies(html, URL)), [])

    def test_scholarly_abstract_is_not_classified_as_full_paper(self):
        html = '<meta name="citation_doi" content="10.1000/test"><section id="abstract"><h2>Abstract</h2>'+BODY+'</section>'
        self.assertEqual(base.extract_html_result(html, {'final_url': URL})['outcome'], 'abstract_only')
        self.assertFalse(support.abstract_only(html+'<section><h2>Methods</h2>'+BODY+'</section>'))

    def test_hidden_subscription_template_is_not_a_gate(self):
        html = page().replace('</body>', '<div style="display: none">Subscribe to continue reading</div></body>')
        self.assertFalse(base.detect_paywall(html, URL))

    def test_soft_404_never_turns_recommendations_into_a_body(self):
        html = page(BODY, title='Page not found')
        self.assertEqual(base.extract_html_result(html, {'final_url': URL})['outcome'], 'source_unavailable')

    def test_structured_body_is_plain_text_and_complete(self):
        data = {"@type": "NewsArticle", "url": URL, "articleBody": '<p>'+BODY+'</p><p>Final evidence contradicts the initial promise.</p>'}
        html = f'<script type="application/ld+json">{json.dumps(data)}</script>'
        picked = base.choose_best_extraction(html, URL)
        self.assertIn('Final evidence contradicts', picked['text'])
        self.assertNotIn('<p>', picked['text'])

    def test_ledevoir_inline_links_preserve_following_reporting(self):
        html = (f'<article class="article-text"><p>{BODY}</p>'
                '<div class="extra lire-aussi"><h3>À lire aussi</h3>'
                '<a href="/other">Unrelated training headline</a></div>'
                '<p>The final declaration includes early warnings.</p></article>')
        text = base.choose_best_extraction(html, "https://www.ledevoir.com/economie/123")["text"]
        self.assertIn(BODY.split()[0], text)
        self.assertIn("final declaration", text)
        self.assertNotIn("Unrelated training", text)
        self.assertNotIn("À lire aussi", text)
        from unittest.mock import patch
        with patch.object(base.recovery, "embedded_bodies", return_value=[]) as embedded:
            base.choose_best_extraction(html, URL)
            embedded.assert_called_once_with(html, URL)

    def test_article_recommendations_do_not_become_source_evidence(self):
        main = BODY + '\n\nMarc de Beaucorps, CEO chez Finovox.'
        rail = '\n\nARTICLES SIMILAIRES\n\n' + ('Unrelated AI story and navigation.\n\n' * 60)
        picked = base.choose_best_extraction(page(main + rail), URL)
        self.assertIn('Marc de Beaucorps', picked['text'])
        self.assertNotIn('ARTICLES SIMILAIRES', picked['text'])
        self.assertNotIn('Unrelated AI story', picked['text'])

    def test_generic_similar_footer_after_article_is_removed(self):
        rail = '\n\nSimilaire\n\nEn savoir plus sur Mon Carnet\nSubscribe to get the latest posts.'
        picked = base.choose_best_extraction(page(BODY + rail), URL)
        self.assertNotIn('Similaire', picked['text'])
        self.assertNotIn('Subscribe to get', picked['text'])

    def test_independent_membership_prompt_before_article_is_removed(self):
        prompt = ('Become an Independent member to bookmark this article\n\n'
                  'Want to bookmark your favourite articles and stories to read or reference later? '
                  'Start your Independent Membership today.\n\nJoin today\n\n'
                  'Already a member? Log in\n\n')
        picked = base.choose_best_extraction(page(prompt + BODY), URL)
        self.assertNotIn('Become an Independent member', picked['text'])
        self.assertIn(BODY[:80], picked['text'])

    def test_publisher_siblings_and_private_suffixes(self):
        self.assertTrue(base.same_publisher_site('https://news.arizona.edu/story', 'https://research.arizona.edu/story'))
        self.assertFalse(base.same_publisher_site('https://evil.co.uk/story', 'https://news.co.uk/story'))
        self.assertFalse(base.same_publisher_site('https://evil.github.io/story', 'https://good.github.io/story'))
        self.assertFalse(base.same_publisher_site('https://arizona.edu.evil.com/story', 'https://arizona.edu/story'))

    def test_full_story_link_is_discovered_and_wrong_title_rejected(self):
        html = '<h1>'+TITLE+'</h1><a href="https://news.arizona.edu/news/community">Read more at University of Arizona News</a>'
        links = base.public_alternate_urls(html, 'https://research.arizona.edu/news/community')
        self.assertEqual(links[0]['kind'], 'publisher_linked_full_story')
        self.assertFalse(support.same_article(page(title='Contact the university admissions office'), links[0]['url'], URL, TITLE))

    def test_linked_official_press_release_requires_matching_title(self):
        listing = ('https://www.autoritedelaconcurrence.fr/en/article/'
                   'g7-french-presidency-hosts-competition-summit-regarding-key-inputs-artificial-intelligence')
        full = ('https://www.autoritedelaconcurrence.fr/en/press-release/'
                'g7-french-presidency-hosts-competition-summit-regarding-key-inputs-artificial')
        title = 'G7 French Presidency hosts Competition Summit regarding key inputs into Artificial Intelligence'
        primary = {'outcome': 'too_little_extractable_text', 'final_url': listing,
                   '_html': f'<h1>{title}</h1><a href="{full}">Read the press release</a>'}
        linked = {'outcome': 'stored', 'final_url': full,
                  '_html': page(title=title), 'body_text': BODY}
        with patch.object(base, 'fetch_public_candidate', side_effect=[primary, linked]) as fetch:
            result = base.fetch_and_extract(listing, title)
        self.assertEqual(result['outcome'], 'stored')
        self.assertTrue(result['recovered_from_alternate'])
        self.assertEqual(fetch.call_args.kwargs['kind'], 'publisher_linked_full_story')
        self.assertEqual(result['body_text'], BODY)
        unrelated = {**linked, '_html': page(title='Unrelated competition decision')}
        with patch.object(base, 'fetch_public_candidate', side_effect=[primary, unrelated]), patch.object(
                base, 'render_fallback', return_value={'outcome': 'browser_timeout'}):
            held = base.fetch_and_extract(listing, title)
        self.assertNotEqual(held['outcome'], 'stored')
        self.assertNotIn('body_text', held)

    def test_official_press_release_body_uses_named_text_field(self):
        url = ('https://www.autoritedelaconcurrence.fr/en/press-release/'
               'g7-french-presidency-hosts-competition-summit-regarding-key-inputs-artificial')
        html = ('<html><title>G7 French Presidency hosts Competition Summit</title>'
                '<div class="field--name-body">Short notice.</div>'
                '<div class="field--name-field-texte">' + BODY + '</div></html>')
        with patch.object(base.trafilatura, 'extract', return_value=''):
            picked = base.choose_best_extraction(html, url)
        self.assertIn('Paragraph 7', picked['text'])
        self.assertEqual(picked['method'], 'semantic_html')
        with patch.object(base.trafilatura, 'extract', return_value=''):
            unrelated = base.choose_best_extraction(html, 'https://other.example.com/story')
        self.assertEqual(unrelated['word_count'], 0)

    def test_feed_accepts_only_matching_full_content(self):
        xml = f'<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item><link>{URL}</link><title>{TITLE}</title><description>summary only</description><content:encoded><![CDATA[<p>{BODY}</p>]]></content:encoded></item></channel></rss>'.encode()
        self.assertIn('Paragraph 7', publisher_content(xml, 'application/rss+xml', URL)['text'])
        self.assertIsNone(publisher_content(xml, 'application/rss+xml', URL+'-other'))
        self.assertIsNone(publisher_content(f'<rss><channel><item><link>{URL}</link><description>{BODY}</description></item></channel></rss>'.encode(), 'application/rss+xml', URL))

    def test_xml_entities_are_never_expanded(self):
        self.assertIsNone(publisher_content(b'<!DOCTYPE rss [<!ENTITY x SYSTEM "file:///etc/passwd">]><rss>&x;</rss>', 'application/rss+xml', URL))

    def test_cms_requires_public_exact_article(self):
        post = {'status': 'publish', 'link': URL, 'title': {'rendered': TITLE}, 'content': {'rendered': '<p>'+BODY+'</p>', 'protected': False}}
        self.assertIsNotNone(publisher_content(json.dumps(post).encode(), 'application/json', URL))
        for replacement in ({'link': URL+'-other'}, {'status': 'private'}, {'content': {'rendered': BODY, 'protected': True}}):
            self.assertIsNone(publisher_content(json.dumps({**post, **replacement}).encode(), 'application/json', URL))

    def test_real_blank_pdf_requires_manual_review(self):
        from pypdf import PdfWriter
        writer = PdfWriter()
        writer.add_blank_page(width=120, height=120)
        buf = io.BytesIO()
        writer.write(buf)
        with self.assertRaisesRegex(ValueError, 'without usable text'):
            pdf_content(buf.getvalue())

    def test_linked_pdf_preserves_all_pages_and_rejects_missing_text(self):
        class Reader:
            is_encrypted = False
            pages = [SimpleNamespace(extract_text=lambda: BODY), SimpleNamespace(extract_text=lambda: 'SECOND PAGE '+BODY)]
        with patch('pypdf.PdfReader', return_value=Reader()):
            self.assertIn('SECOND PAGE', pdf_content(b'pdf')['text'])
            Reader.pages[1] = SimpleNamespace(extract_text=lambda: '')
            with self.assertRaises(ValueError):
                pdf_content(b'pdf')

    def test_no_fallback_after_real_access_refusal(self):
        for reason in ('blocked_paywall_or_login', 'blocked_bot_challenge', 'blocked_robots', 'blocked_access_control', 'blocked_tdm_reserved'):
            with patch.object(base, 'fetch_public_candidate', return_value={'outcome': reason, '_html': page()}), patch.object(base, 'render_fallback') as render:
                self.assertEqual(base.fetch_and_extract(URL)['outcome'], reason)
                render.assert_not_called()

    def test_full_story_recovery_records_identity_and_provenance(self):
        linked = 'https://www.example.com/research/new-community-tools'
        primary = {'outcome': 'too_little_extractable_text', 'final_url': URL, '_html': f'<h1>{TITLE}</h1><a href="{linked}">Read the full article</a>'}
        alternate = {'outcome': 'stored', 'final_url': linked, '_html': page(), 'body_text': BODY}
        with patch.object(base, 'fetch_public_candidate', side_effect=[primary, alternate]):
            result = base.fetch_and_extract(URL)
        self.assertEqual(result['body_text'], BODY)
        self.assertTrue(result['recovered_from_alternate'])
        self.assertEqual(len(result['recovery_trace']), 2)
        self.assertNotIn('_html', result)

    def test_browser_failure_does_not_become_a_complete_body(self):
        primary = {'outcome': 'too_little_extractable_text', 'final_url': URL, '_html': '<div id="app"></div>'}
        with patch.object(base, 'fetch_public_candidate', return_value=primary), patch.object(base, 'render_fallback', return_value={'outcome': 'browser_timeout'}):
            result = base.fetch_and_extract(URL)
        self.assertEqual(result['outcome'], 'browser_timeout')
        self.assertNotIn('body_text', result)

    def test_long_retry_after_is_deferred(self):
        r = response('', status=429)
        r.headers['Retry-After'] = '120'
        with patch.object(base, 'public_url', return_value=True), patch.object(base.requests, 'get', return_value=r) as get, patch.object(base.time, 'sleep') as sleep:
            returned, _, _ = base.public_get(URL, timeout=(2, 2), accept='text/html')
        self.assertEqual(returned.status_code, 429)
        self.assertEqual(get.call_count, 1)
        sleep.assert_not_called()

    def test_private_network_urls_are_rejected(self):
        for url in ('file:///etc/passwd', 'http://localhost/x', 'http://127.0.0.1/x', 'http://169.254.169.254/latest/meta-data', 'http://user:pass@example.com/'):
            self.assertFalse(base.public_url(url))

    @unittest.skipUnless(os.environ.get('AIEO_TEST_BROWSER') == '1', 'Browser smoke test runs in the enrichment workflow after Chromium installation')
    def test_real_browser_renders_javascript_article(self):
        text = json.dumps(BODY)
        html = '<title>'+TITLE+'</title><article></article><script>setTimeout(()=>{document.querySelector("article").innerText='+text+'}, 300)</script>'
        with patch.dict(os.environ, {'AIEO_RENDER_ARTICLES': '1'}):
            result = base.render_fallback({'final_url': URL, '_html': html})
        self.assertEqual(result['outcome'], 'stored', result)
        self.assertIn('Paragraph 7', result['body_text'])


class PolicyDiscoveryTests(unittest.TestCase):
    """Exercise observed discovery failures through real HTTP/extraction code."""

    ROBOTS = 'https://news.example.com/robots.txt'
    TDM = 'https://news.example.com/.well-known/tdmrep.json'

    def tearDown(self):
        base._POLICY_CACHE.clear()

    def collect(self, *, robots=None, tdm=None, article=None, extra=None):
        base._POLICY_CACHE.clear()
        replies = {
            self.ROBOTS: robots if robots is not None else response('User-agent: *\nDisallow:', 'text/plain'),
            self.TDM: tdm if tdm is not None else response('', status=404),
            URL: article if article is not None else response(page()),
            **(extra or {}),
        }
        fetched = []

        def get(url, **kwargs):
            fetched.append(url)
            item = replies[url]
            if isinstance(item, Exception):
                raise item
            item.url = url
            return item

        with patch.object(base, 'public_url', return_value=True), patch.object(base.requests, 'get', side_effect=get), patch.object(base.time, 'sleep'):
            result = base.fetch_public_candidate(URL, kind='original')
        return result, fetched

    def test_optional_endpoint_4xx_does_not_block_an_accessible_article(self):
        # The actual W36 failures include nine 403s and one 400 at this
        # endpoint. They must not masquerade as article-access responses.
        for status in (400, 401, 403, 404, 406, 410):
            with self.subTest(status=status):
                result, fetched = self.collect(tdm=response('', status=status))
                self.assertEqual(result['outcome'], 'stored')
                self.assertIn('Paragraph 7', result['body_text'])
                self.assertEqual(fetched, [self.ROBOTS, self.TDM, URL])
                self.assertEqual(result['tdm']['reservation'], 'unset')
                self.assertEqual(result['tdm']['check_state'], 'not_implemented')
                self.assertEqual(result['tdm']['http_status'], status)

    def test_html_or_plain_text_at_optional_endpoint_is_not_a_declaration(self):
        for text, mime in (('<html><title>Publisher home</title></html>', 'text/html'),
                           ('Not found', 'text/plain'), ('', 'text/plain')):
            with self.subTest(mime=mime, text=text):
                result, fetched = self.collect(tdm=response(text, mime))
                self.assertEqual(result['outcome'], 'stored')
                self.assertEqual(result['tdm']['check_state'], 'not_implemented')
                self.assertEqual(result['tdm']['reservation'], 'unset')
                trace = base.trace_item(result, requested_url=URL, kind='original')
                self.assertEqual(trace['tdm_http_status'], 200)
                self.assertEqual(trace['tdm_check_state'], 'not_implemented')
                self.assertIn('DecodeError', trace['tdm_error_class'])
                self.assertNotIn('Paragraph', json.dumps(trace))
                self.assertEqual(fetched[-1], URL)

    def test_robots_406_no_longer_stops_article_retrieval(self):
        result, fetched = self.collect(robots=response('', status=406))
        self.assertEqual(result['outcome'], 'stored')
        self.assertEqual(result['robots_detail']['policy_state'], 'unavailable_4xx')
        self.assertEqual(result['robots_detail']['http_status'], 406)
        self.assertEqual(fetched[-1], URL)

    def test_temporary_policy_failures_are_still_deferred_before_article_fetch(self):
        for resource in ('robots', 'tdm'):
            for status in (408, 425, 429, 500, 502, 503, 504):
                with self.subTest(resource=resource, status=status):
                    result, fetched = self.collect(**{resource: response('', status=status)})
                    self.assertEqual(result['outcome'], resource+'_unavailable')
                    self.assertNotIn(URL, fetched)
                    self.assertNotIn('body_text', result)

    def test_tls_and_network_failures_are_not_interpreted_as_absent_files(self):
        for resource in ('robots', 'tdm'):
            for error in (base.requests.exceptions.SSLError('certificate verification failed'),
                          base.requests.exceptions.Timeout('connection timed out')):
                with self.subTest(resource=resource, error=type(error).__name__):
                    result, fetched = self.collect(**{resource: error})
                    self.assertEqual(result['outcome'], resource+'_unavailable')
                    self.assertNotIn(URL, fetched)

    def test_malformed_declared_json_is_deferred_instead_of_erasing_rules(self):
        for raw, mime in (('[{"location":"/",', 'text/plain'),
                          ('{"location":"/","tdm-reservation":1}', 'application/json'),
                          ('null', 'application/json'), ('<html>Broken response</html>', 'application/json')):
            with self.subTest(raw=raw, mime=mime):
                result, fetched = self.collect(tdm=response(raw, mime))
                self.assertEqual(result['outcome'], 'tdm_unavailable')
                self.assertEqual(result['tdm']['check_state'], 'invalid')
                self.assertNotIn(URL, fetched)

    def test_explicit_site_reservation_remains_blocked_even_with_wrong_mime(self):
        rules = json.dumps([None, {'location': '/', 'tdm-reservation': 1,
                                  'tdm-policy': 'https://news.example.com/licensing'}])
        result, fetched = self.collect(tdm=response(rules, 'text/plain'))
        self.assertEqual(result['outcome'], 'blocked_tdm_reserved')
        self.assertEqual(result['tdm']['policy'], 'https://news.example.com/licensing')
        self.assertNotIn(URL, fetched)

    def test_article_tdm_headers_and_meta_are_checked_after_discovery_403(self):
        for signal in ('header', 'meta'):
            with self.subTest(signal=signal):
                r = response(page(extra='<meta name="tdm-reservation" content="1">' if signal == 'meta' else ''))
                if signal == 'header':
                    r.headers['tdm-reservation'] = '1'
                result, fetched = self.collect(tdm=response('', status=403), article=r)
                self.assertEqual(result['outcome'], 'blocked_tdm_reserved')
                self.assertEqual(fetched[-1], URL)
                self.assertNotIn('body_text', result)

    def test_article_access_controls_and_paywalls_are_not_discovery_failures(self):
        for r, expected in ((response(page(), status=403), 'blocked_access_control'),
                            (response(page(), status=401), 'blocked_access_control'),
                            (response(page(BODY+' Subscribe to continue reading')), 'blocked_paywall_or_login'),
                            (response('<h1>Verify you are human</h1>'), 'blocked_bot_challenge'),
                            (response(page('Only a short preview.')), 'too_little_extractable_text')):
            with self.subTest(expected=expected, status=r.status_code):
                result, fetched = self.collect(tdm=response('', status=403), article=r)
                self.assertEqual(result['outcome'], expected)
                self.assertNotIn('body_text', result)
                self.assertEqual(fetched[-1], URL)

    def test_robots_exclusions_and_auth_refusals_still_stop_before_article(self):
        for r in (response('User-agent: *\nDisallow: /', 'text/plain'),
                  response('', status=401), response('', status=403)):
            with self.subTest(status=r.status_code):
                result, fetched = self.collect(robots=r)
                self.assertEqual(result['outcome'], 'blocked_robots')
                self.assertEqual(fetched, [self.ROBOTS])

    def test_redirect_target_gets_its_own_discovery_and_access_checks(self):
        redirect = response('', status=302)
        redirect.headers['location'] = 'https://other.example.com/story'
        result, fetched = self.collect(tdm=response('', status=403), article=redirect,
            extra={'https://other.example.com/robots.txt': response('User-agent: *\nDisallow: /', 'text/plain')})
        self.assertEqual(result['outcome'], 'blocked_robots')
        self.assertNotIn('https://other.example.com/story', fetched)
        self.assertNotIn('body_text', result)


class ResumeTests(unittest.TestCase):
    def test_one_article_scope_requires_release_membership(self):
        self.assertEqual(runner.narrow_article_scope({"a", "b"}, "a"), {"a"})
        self.assertEqual(runner.narrow_article_scope({"a", "b"}, ""), {"a", "b"})
        with self.assertRaises(SystemExit):
            runner.narrow_article_scope({"a", "b"}, "c")
        with self.assertRaises(SystemExit):
            runner.narrow_article_scope(None, "a")

    def test_v7_policy_failures_are_retried_once_by_v8(self):
        now = datetime.now(timezone.utc)
        for outcome in ('tdm_unavailable', 'robots_unavailable'):
            with self.subTest(outcome=outcome):
                detail = {'retrieval_method': 'publisher_body_recovery_v7_consent_2026_09_08', 'attempted_at': now.isoformat()}
                self.assertFalse(runner.should_skip('a', set(), {'a': outcome}, 'retryable', detail=detail, now=now)[0])
                self.assertTrue(runner.should_skip('a', {'a'}, {'a': outcome}, 'all', detail=detail, now=now)[0])

    def test_old_false_blocks_are_rechecked_but_saved_bodies_are_reused(self):
        prior = {'a': 'blocked_bot_challenge'}
        self.assertFalse(runner.should_skip('a', set(), prior, 'retryable', detail={'retrieval_method': 'safe_public_recovery_v4'})[0])
        self.assertTrue(runner.should_skip('a', {'a'}, prior, 'all')[0])

    def test_terminal_results_have_cooldowns_not_permanent_blacklisting(self):
        now = datetime.now(timezone.utc)
        detail = {'retrieval_method': base.RECOVERY_STRATEGY_VERSION, 'attempted_at': now.isoformat()}
        prior = {'a': 'blocked_robots'}
        self.assertTrue(runner.should_skip('a', set(), prior, 'retryable', detail=detail, now=now)[0])
        self.assertFalse(runner.should_skip('a', set(), prior, 'retryable', detail=detail, now=now+timedelta(days=8))[0])

    def test_continuation_pass_does_not_repeat_this_sessions_failures(self):
        detail = {'metadata': {'recovery_session': 'run-1'}}
        self.assertTrue(runner.should_skip('a', set(), {'a': 'http_error'}, 'all', detail=detail, session_id='run-1')[0])
        self.assertFalse(runner.should_skip('a', set(), {'a': 'http_error'}, 'all', detail=detail, session_id='run-2')[0])

    def test_stored_attempt_without_a_saved_snapshot_is_retried(self):
        self.assertFalse(runner.should_skip('a', set(), {'a': 'stored'}, 'retryable', detail={'retrieval_method': base.RECOVERY_STRATEGY_VERSION})[0])

    def test_failed_snapshot_insert_preserves_existing_body(self):
        actions = []
        class Query:
            def select(self, *a): actions.append('select'); return self
            def eq(self, *a): return self
            def execute(self): return SimpleNamespace(data=[{'text_sha256': 'old'}])
            def upsert(self, payload, **kw):
                actions.append('upsert')
                if payload['is_current']: raise AssertionError('Must stage first')
                raise RuntimeError('Database connection dropped')
            def update(self, *a): actions.append('update'); return self
        client = SimpleNamespace(table=lambda *a: Query())
        with self.assertRaises(RuntimeError):
            base.store_snapshot(client, {'article_id': 'a'}, URL, {'body_text': BODY})
        self.assertEqual(actions, ['select', 'upsert'])


class MemoryDatabase:
    """Exercise the real CLI, snapshot promotion, attempt ledger and reports."""
    def __init__(self):
        self.tables = {'articles': [{'article_id': 'a', 'url': URL, 'title': TITLE}, {'article_id': 'b', 'url': URL+'-b', 'title': TITLE}],
            'brief_article_content_snapshots': [{'article_id': 'a', 'body_text': BODY, 'text_sha256': base.sha256_text(BODY), 'is_current': True}],
            'brief_article_fetch_attempts': []}
        self.fail_write = False

    def table(self, name):
        db = self
        class Query:
            def __init__(self):
                self.filters, self.payload, self.mode, self.bounds = [], None, 'select', (0, 10000)
            def select(self, *a): return self
            def order(self, *a, **kw): return self
            def eq(self, key, value): self.filters.append(lambda row: row.get(key) == value); return self
            def in_(self, key, values): self.filters.append(lambda row: row.get(key) in values); return self
            def range(self, lo, hi): self.bounds = (lo, hi+1); return self
            def update(self, payload): self.mode, self.payload = 'update', payload; return self
            def upsert(self, payload, **kw): self.mode, self.payload = 'upsert', payload; return self
            def insert(self, payload): self.mode, self.payload = 'insert', payload; return self
            def execute(self):
                table = db.tables[name]
                matching = [row for row in table if all(f(row) for f in self.filters)]
                if self.mode == 'select':
                    return SimpleNamespace(data=copy.deepcopy(matching[self.bounds[0]:self.bounds[1]]))
                if db.fail_write: raise RuntimeError('Simulated storage failure')
                if self.mode == 'update':
                    for row in matching: row.update(copy.deepcopy(self.payload))
                else:
                    value = copy.deepcopy(self.payload)
                    value.setdefault('attempted_at', datetime.now(timezone.utc).isoformat())
                    if self.mode == 'upsert':
                        table[:] = [r for r in table if (r.get('article_id'), r.get('text_sha256')) != (value.get('article_id'), value.get('text_sha256'))]
                    table.append(value)
                return SimpleNamespace(data=[])
        return Query()


class RecoveryCLITests(unittest.TestCase):
    def run_recovery(self, db, fetch_result=None, fetch_exception=None):
        temporary = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(temporary)
        release = root/'data/releases/weekly/2026-W36.json'
        release.parent.mkdir(parents=True)
        release.write_text(json.dumps({'units': {'coverage_articles': [{'article_id': 'a'}, {'article_id': 'b'}]}}))
        report = root/'report.json'
        self.enterContext(patch.object(runner, 'ROOT', root))
        self.enterContext(patch.object(runner, 'create_client', return_value=db))
        self.enterContext(patch.dict(os.environ, {'SUPABASE_URL': 'https://unused.example', 'SUPABASE_SECRET_KEY': 'fixture', 'GITHUB_OUTPUT': str(root/'outputs'), 'GITHUB_STEP_SUMMARY': str(root/'summary')}))
        self.enterContext(patch.object(sys, 'argv', ['recover', '--scope', 'release', '--release-id', '2026-W36', '--retry-mode', 'all', '--sleep', '0', '--session-id', 'one', '--report-output', str(report)]))
        self.enterContext(patch('sys.stdout', new=io.StringIO()))
        default_result = {'outcome': 'stored', 'body_text': BODY+' New recovered ending.', 'final_url': URL+'-b', 'extraction_method': 'semantic_html'}
        with patch.object(base, 'fetch_and_extract', return_value=fetch_result if fetch_result is not None else default_result, side_effect=fetch_exception) as fetch:
            result = runner.main()
        return result, json.loads(report.read_text()), fetch.call_count

    def test_policy_details_survive_storage_and_reach_the_owner_report(self):
        db = MemoryDatabase()
        failure = {'outcome': 'tdm_unavailable', 'robots_url': URL+'/robots.txt',
            'robots_detail': {'http_status': 200, 'policy_state': 'parsed'},
            'tdm': {'url': URL+'/.well-known/tdmrep.json', 'http_status': 200,
                'check_state': 'unavailable', 'error_class': 'JSONDecodeError',
                'error_message': 'Expecting value: line 1 column 1', 'request_attempts': [{'attempt': 1, 'http_status': 200}]}}
        result, report, _ = self.run_recovery(db, fetch_result=failure)
        row = next(row for row in report['articles'] if row['article_id'] == 'b')
        self.assertEqual(row['robots_http_status'], 200)
        self.assertEqual(row['tdm_http_status'], 200)
        self.assertEqual(row['tdm_error_class'], 'JSONDecodeError')
        self.assertEqual(row['tdm_check_state'], 'unavailable')
        self.assertEqual(report['new_bodies_saved'], 0)
        meta = db.tables['brief_article_fetch_attempts'][0]['metadata']
        self.assertEqual(meta['tdm_request_attempts'], [{'attempt': 1, 'http_status': 200}])
        self.assertNotIn(BODY, json.dumps(report))

    def test_unexpected_parser_error_reports_its_location_without_losing_saved_body(self):
        db = MemoryDatabase()
        _, report, _ = self.run_recovery(db, fetch_exception=AttributeError("'NoneType' object has no attribute 'get'"))
        row = next(row for row in report['articles'] if row['article_id'] == 'b')
        self.assertEqual(row['outcome'], 'exception')
        self.assertEqual(row['error_class'], 'AttributeError')
        self.assertIn('brief_backfill_article_content_resumable.py:main:', row['error_location'])
        self.assertNotIn('/', row['error_location'])
        self.assertEqual(report['new_bodies_saved'], 0)
        self.assertEqual(report['target_articles_with_full_body'], 1)
        self.assertNotIn(BODY, json.dumps(report))

    def test_cli_saves_only_missing_body_and_reports_every_article(self):
        db = MemoryDatabase()
        result, report, fetched = self.run_recovery(db)
        self.assertEqual(result, 0)
        self.assertEqual(fetched, 1)
        self.assertEqual(report['new_bodies_saved'], 1)
        self.assertEqual(report['target_articles_with_full_body'], 2)
        self.assertEqual(report['remaining_unattempted'], 0)
        self.assertEqual(len(report['articles']), 2)
        self.assertNotIn(BODY, json.dumps(report))
        self.assertEqual(db.tables['brief_article_fetch_attempts'][0]['metadata']['recovery_session'], 'one')

    def test_cli_storage_failure_is_red_and_does_not_claim_recovery(self):
        db = MemoryDatabase()
        db.fail_write = True
        result, report, _ = self.run_recovery(db)
        self.assertEqual(result, 1)
        self.assertEqual(report['new_bodies_saved'], 0)
        self.assertEqual(report['target_articles_with_full_body'], 1)
        self.assertEqual(report['counts']['db_error'], 1)

    def test_second_run_reuses_both_saved_bodies_without_fetching(self):
        db = MemoryDatabase()
        self.run_recovery(db)
        result, report, fetched = self.run_recovery(db)
        self.assertEqual(result, 0)
        self.assertEqual(fetched, 0)
        self.assertEqual(report['new_bodies_saved'], 0)


if __name__ == '__main__':
    unittest.main()
