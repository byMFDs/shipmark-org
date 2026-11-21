"""Адреса відвідувача за роутером Heroku: підробка лівої частини X-Forwarded-For не обходить ліміт, різні люди не ділять один.

Client address behind Heroku's router (support/antispam.client_ip): the router APPENDS the real address to
X-Forwarded-For, so only the rightmost entry (TRUSTED_PROXY_COUNT from the right) is trusted. The tests go through the
real rate limits (people search on Discover, the support form), not only the helper."""
import time

from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from accounts import people
from accounts.people import visitor_key
from support import antispam
from support.antispam import client_ip, ip_key
from support.models import SupportMessage

HEROKU = {"CLIENT_IP_HEADER": "HTTP_X_FORWARDED_FOR"}
ROUTER = "10.1.2.3"  # what REMOTE_ADDR is behind the router: the same for every visitor


def forwarded(chain):
    """Запит, як його бачить застосунок за роутером: X-Forwarded-For і адреса роутера."""
    return RequestFactory().get("/", HTTP_X_FORWARDED_FOR=chain, REMOTE_ADDR=ROUTER)


class ProxyIpTests(SimpleTestCase):
    """Яку адресу бере client_ip за різних налаштувань."""

    # Звіряє захист підтримки й пошуку від підставленої адреси.
    @override_settings(**HEROKU)
    def test_spoofed_prefix_does_not_change_the_support_or_people_ip(self):
        keys = []
        people_keys = []
        for prefix in ("192.0.2.10", "192.0.2.11, 192.0.2.12"):
            request = forwarded(prefix + ", 198.51.100.23")
            self.assertEqual(client_ip(request), "198.51.100.23")
            keys.append(ip_key(client_ip(request)))
            request.user = AnonymousUser()
            people_keys.append(visitor_key(request))
        self.assertEqual(keys[0], keys[1])
        self.assertEqual(people_keys[0], people_keys[1])

    # Ігнорує довільний заголовок без довіреного проксі.
    @override_settings(CLIENT_IP_HEADER="")
    def test_forwarded_header_is_ignored_without_an_explicit_trusted_proxy(self):
        request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="192.0.2.10", REMOTE_ADDR="198.51.100.23")
        self.assertEqual(client_ip(request), "198.51.100.23")

    # Вибирає праву адресу для одного проксі.
    @override_settings(**HEROKU, TRUSTED_PROXY_COUNT=1)
    def test_one_trusted_proxy_takes_the_rightmost_entry(self):
        self.assertEqual(client_ip(forwarded("198.51.100.23")), "198.51.100.23")
        self.assertEqual(client_ip(forwarded("  2001:db8::7 ")), "2001:db8::7")

    # Вибирає другу справа для двох проксі.
    @override_settings(**HEROKU, TRUSTED_PROXY_COUNT=2)
    def test_two_trusted_proxies_take_the_second_entry_from_the_right(self):
        self.assertEqual(client_ip(forwarded("192.0.2.66, 198.51.100.23, 10.9.9.9")), "198.51.100.23")

    # Повертається до REMOTE_ADDR при закороткому ланцюгу.
    @override_settings(**HEROKU, TRUSTED_PROXY_COUNT=2)
    def test_a_chain_shorter_than_the_trusted_proxies_falls_back_to_remote_addr(self):
        self.assertEqual(client_ip(forwarded("198.51.100.23")), ROUTER)

    # Повертається до REMOTE_ADDR при відсутньому чи зіпсованому значенні.
    @override_settings(**HEROKU)
    def test_a_missing_or_broken_value_falls_back_to_remote_addr(self):
        self.assertEqual(client_ip(RequestFactory().get("/", REMOTE_ADDR=ROUTER)), ROUTER)
        for chain in ("", "not-an-ip", "198.51.100.23, <script>", "198.51.100.23:443"):
            with self.subTest(chain=chain):
                self.assertEqual(client_ip(forwarded(chain)), ROUTER)


@override_settings(**HEROKU)
class PeopleSearchLimitBehindTheRouterTests(TestCase):
    """Ліміт пошуку людей за роутером: справжня адреса, а не підроблена й не адреса роутера."""

    # Готує кеш і тестові дані пошуку.
    def setUp(self):
        cache.clear()

    # Надсилає пошук із заголовком від проксі.
    def search(self, chain):
        return self.client.get(reverse("pages:explore"), {"tab": "people", "q": "ann"},
                               HTTP_X_FORWARDED_FOR=chain, REMOTE_ADDR=ROUTER)

    # Перевіряє, що новий лівий запис не скидає ліміт пошуку.
    def test_a_new_fake_left_address_on_every_request_does_not_reset_the_limit(self):
        for n in range(people.RATE_LIMIT_ANON):
            self.assertEqual(self.search(f"192.0.2.{n % 250}, 198.51.100.23").status_code, 200)
        self.assertEqual(self.search("203.0.113.99, 198.51.100.23").status_code, 429)

    # Звіряє різні ліміти пошуку для різних клієнтів.
    def test_different_visitors_do_not_share_one_limit(self):
        for _ in range(people.RATE_LIMIT_ANON + 1):
            self.search("198.51.100.23")
        self.assertEqual(self.search("198.51.100.23").status_code, 429)
        self.assertEqual(self.search("198.51.100.24").status_code, 200)  # someone else behind the same router


@override_settings(**HEROKU)
class SupportFormLimitBehindTheRouterTests(TestCase):
    """Ліміт форми підтримки за роутером (3 на годину на хеш адреси)."""

    # Очищає кеш і готує форму підтримки.
    def setUp(self):
        cache.clear()

    # Надсилає тестову форму підтримки з проксі.
    def send(self, chain, n):
        client = self.client_class()  # a new session each time: only the address can connect the messages
        data = {"category": "bug", "subject": "Badge date", "email": f"p{n}@example.com",
                "body": f"The badge on my project page shows the wrong date, case {n}.",
                "started": antispam.issue_token(time.time() - 10)}
        with self.captureOnCommitCallbacks(execute=True):
            return client.post("/support/", data, HTTP_X_FORWARDED_FOR=chain, REMOTE_ADDR=ROUTER)

    # Перевіряє ліміт підтримки попри підроблену ліву адресу.
    def test_a_fake_left_address_does_not_bypass_the_limit(self):
        for n in range(3):
            self.assertEqual(self.send(f"192.0.2.{n}, 198.51.100.23", n).status_code, 302)
        self.assertEqual(self.send("192.0.2.200, 198.51.100.23", 9).status_code, 400)
        self.assertEqual(SupportMessage.objects.count(), 3)

    # Звіряє окремі ліміти двох відвідувачів.
    def test_different_visitors_do_not_share_one_limit(self):
        for n in range(3):
            self.assertEqual(self.send("198.51.100.23", n).status_code, 302)
        self.assertEqual(self.send("198.51.100.23", 7).status_code, 400)
        self.assertEqual(self.send("198.51.100.24", 8).status_code, 302)
