"""Full corpus coverage and honest type-specific file overviews."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('brief_validator', Path(__file__).resolve().parents[1]/'scripts/validate_skill.py')
validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)


def authored(body, summary='说明具体用途与下一步。'):
    sha=hashlib.sha256(body.strip().encode('utf-8')).hexdigest()
    return f'<!-- yunshu-summary:{sha} -->\n{summary}\n<!-- /yunshu-summary -->\n'+body


class CoverageTests(unittest.TestCase):
    def test_whole_package_has_current_briefs(self):
        result=validator.validate(Path(__file__).resolve().parents[1])
        self.assertTrue(result['ok'],result['errors'])
        self.assertGreaterEqual(result['briefs']['total'], result['markdown_scanned'])
        self.assertEqual(result['briefs']['total'],result['briefs']['current'])

    def test_unlinked_missing_stale_duplicate_and_empty_are_caught(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);p=root/'unlinked.md'
            for text, status in [('body','missing'),(authored('body')+'changed','stale'),
                                  (authored('body')+authored('body'),'malformed'),
                                  (authored('body',' '),'malformed'),
                                  ('<!-- yunshu-summary:bad -->','malformed'),
                                  (authored('body'),'current')]:
                with self.subTest(status=status):
                    p.write_text(text,encoding='utf-8')
                    counts,errors=validator.brief_coverage(root)
                    self.assertEqual(counts[status],1)
                    self.assertEqual(bool(errors),status!='current')

    def test_frontmatter_must_stay_first_and_crlf_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);p=root/'SKILL.md'
            front='---\nname: example\ndescription: example\n---\n';body=front+'# 原文\n'
            text=authored(body)
            p.write_bytes(text.encode('utf-8'))
            self.assertEqual(validator.brief_coverage(root)[0]['malformed'],1)
            marker=text[:text.index(front)]
            p.write_bytes((front+marker+'# 原文\n').replace('\n','\r\n').encode('utf-8'))
            self.assertEqual(validator.brief_coverage(root)[0]['current'],1)

