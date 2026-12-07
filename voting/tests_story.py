from django.test import TestCase
from django.urls import reverse


class StoryPageTests(TestCase):
    def test_story_page_renders(self):
        resp = self.client.get(reverse("story"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "outSvg")
        self.assertContains(resp, reverse("login"))
        self.assertContains(resp, reverse("register"))
