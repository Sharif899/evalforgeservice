"""Legal, contact and pricing pages, linked from the homepage."""


def test_legal_pages_render_with_operator_and_contact(client):
    expectations = {
        "/terms": "Terms of Service",
        "/privacy": "Privacy Policy",
        "/refund": "Refund Policy",
        "/contact": "Contact",
        "/plans": "Pricing",
    }
    for path, title in expectations.items():
        response = client.get(path)
        assert response.status_code == 200, path
        assert "text/html" in response.headers["content-type"]
        assert title in response.text
        assert "Sherif Olabode" in response.text
        assert "sherifolabode@gmail.com" in response.text
        for link in ("/terms", "/privacy", "/refund", "/contact",
                     "/plans"):
            assert f'href="{link}"' in response.text


def test_pricing_pages_stay_honest_about_billing(client):
    page = client.get("/plans").text
    assert "No checkout is enabled" in page
    assert "Community" in page and "Pilot" in page
    assert "Enterprise" in page
    data = client.get("/pricing").json()
    assert data["billing_enabled"] is False


def test_refund_page_covers_pilots_and_future_subscriptions(client):
    page = client.get("/refund").text
    assert "nothing on this" in page and "charges a card" in page
    assert "work not yet performed" in page
    assert "original payment method" in page


def test_homepage_links_legal_contact_pricing_dashboard(client):
    page = client.get("/").text
    for link in ("/dashboard", "/plans", "/terms", "/privacy",
                 "/refund", "/contact"):
        assert f'href="{link}"' in page
