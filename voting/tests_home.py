from django.urls import reverse

from .tests import BaseCase


class HomeStoryTests(BaseCase):
    def test_home_has_all_sections(self):
        r = self.client.get(reverse("home"))
        for sid in ("hpStory", "hpJourney", "hpDemo"):
            self.assertContains(r, f'id="{sid}"')
        self.assertContains(r, reverse("register"))
        self.assertContains(r, reverse("register_existing"))
        self.assertContains(r, "home.css")
        self.assertContains(r, "home.js")

    def test_home_in_tamil(self):
        self.client.get(reverse("set_language", args=["ta"]))
        r = self.client.get(reverse("home"))
        self.assertContains(r, "ஒவ்வொரு வாக்கும், எண்ணப்படும்.")
        self.assertContains(r, "இப்போதே விண்ணப்பியுங்கள்")
        self.assertContains(r, "உங்கள் பயணம்")
        self.assertContains(r, "உங்கள் விண்ணப்பம்")
        self.assertNotContains(r, ">Apply now<")
        self.assertNotContains(r, ">Next-day results<")

    def test_logged_in_voter_sees_dashboard_button(self):
        self.client.force_login(self.kavya.user)
        r = self.client.get(reverse("home"))
        self.assertContains(r, reverse("dashboard"))
        self.assertNotContains(r, ">Apply now")
