#!/usr/bin/env python3
"""Standard JSON CLI wrapper for Stripe API."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

BASE_URL = "https://api.stripe.com/v1"
# Auth: set STRIPE_SECRET_KEY env var, or configure macOS keychain lookup
# via STRIPE_KEYCHAIN_PATH, STRIPE_KEYCHAIN_SERVICE, STRIPE_KEYCHAIN_ACCOUNT.
ENV_KEY = "STRIPE_SECRET_KEY"
KEYCHAIN_PATH = os.environ.get(
    "STRIPE_KEYCHAIN_PATH",
    os.path.expanduser("~/Library/Keychains/login.keychain-db"),
)
KEYCHAIN_SERVICE = os.environ.get("STRIPE_KEYCHAIN_SERVICE", "stripe/secret_key")
KEYCHAIN_ACCOUNT = os.environ.get("STRIPE_KEYCHAIN_ACCOUNT", "default")


def _is_tty() -> bool:
    return sys.stdout.isatty()


def _color(text: str, code: str, enabled: bool) -> str:
    if not enabled:
        return text
    return f"\033[{code}m{text}\033[0m"


def _print_success(payload: Any, *, use_color: bool) -> None:
    print(_color(json.dumps(payload, indent=2), "32", use_color))


def _print_error(message: str, *, status: int | None = None, use_color: bool = False) -> None:
    body: dict[str, Any] = {"success": False, "error": message}
    if status is not None:
        body["status"] = status
    print(_color(json.dumps(body, indent=2), "31", use_color), file=sys.stderr)


def _usage() -> str:
    return """Usage: stripe-cli.py [--json] <command> [<args>]

Core:
  customers list [--limit N] [--email EMAIL]
  customers get <id>
  customers create --email EMAIL [--name NAME] [--phone PHONE]

Payments:
  charges list [--limit N] [--customer CUSTOMER_ID]
  charges get <id>
  payments list [--limit N] [--customer CUSTOMER_ID]
  payments get <id>

Products & Prices:
  products list [--limit N]
  products get <id>
  products create --name NAME [--description DESC]
  prices list [--limit N] [--product PRODUCT_ID]
  prices create --product PRODUCT_ID --amount CENTS --currency USD [--recurring-interval month|year]

Invoices:
  invoices list [--limit N] [--customer CUSTOMER_ID] [--status STATUS]
  invoices get <id>
  invoices create --customer CUSTOMER_ID [--auto-advance]
  invoices send <id>
  invoices void <id>

Subscriptions:
  subscriptions list [--limit N] [--customer CUSTOMER_ID] [--status STATUS]
  subscriptions get <id>
  subscriptions create --customer CUSTOMER_ID --price PRICE_ID
  subscriptions cancel <id>

Account:
  account
  balance

Utility:
  test
"""


def _fetch_key_from_keychain() -> str | None:
    cmd = [
        "security",
        "find-generic-password",
        "-s",
        KEYCHAIN_SERVICE,
        "-a",
        KEYCHAIN_ACCOUNT,
        "-w",
        KEYCHAIN_PATH,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return None

    if proc.returncode != 0:
        return None

    key = proc.stdout.strip()
    return key or None


def _get_api_key() -> str:
    env_key = os.environ.get(ENV_KEY, "").strip()
    if env_key:
        return env_key

    keychain_key = _fetch_key_from_keychain()
    if keychain_key:
        return keychain_key

    raise RuntimeError(
        f"Stripe API key not found. Set {ENV_KEY} or configure keychain item "
        f"service={KEYCHAIN_SERVICE} account={KEYCHAIN_ACCOUNT}."
    )


def _request(
    api_key: str,
    method: str,
    path: str,
    *,
    query: dict[str, Any] | None = None,
    form: dict[str, Any] | None = None,
) -> Any:
    url = f"{BASE_URL}{path}"
    if query:
        clean_query = {k: v for k, v in query.items() if v is not None}
        if clean_query:
            url = f"{url}?{urllib.parse.urlencode(clean_query)}"

    headers = {
        "Authorization": f"Bearer {api_key}",
    }
    data: bytes | None = None

    if form is not None:
        clean_form = {k: v for k, v in form.items() if v is not None}
        data = urllib.parse.urlencode(clean_form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            if not raw:
                return {}
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        status = exc.code
        message = f"HTTP {status}"
        try:
            err_raw = exc.read().decode("utf-8")
            if err_raw:
                parsed = json.loads(err_raw)
                message = parsed.get("error", {}).get("message", message)
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass
        raise RuntimeError(json.dumps({"message": message, "status": status})) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(json.dumps({"message": str(exc.reason), "status": 0})) from exc


def _unwrap_runtime_error(exc: RuntimeError) -> tuple[str, int | None]:
    try:
        parsed = json.loads(str(exc))
        return str(parsed.get("message", str(exc))), parsed.get("status")
    except json.JSONDecodeError:
        return str(exc), None


def _add_common_list_flags(parser: argparse.ArgumentParser, *, include_customer: bool = False, include_status: bool = False, include_email: bool = False, include_product: bool = False) -> None:
    parser.add_argument("--limit", type=int, default=10)
    if include_customer:
        parser.add_argument("--customer")
    if include_status:
        parser.add_argument("--status")
    if include_email:
        parser.add_argument("--email")
    if include_product:
        parser.add_argument("--product")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--json", action="store_true", help="Disable ANSI color output")

    subparsers = parser.add_subparsers(dest="resource")

    customers = subparsers.add_parser("customers")
    customers_sub = customers.add_subparsers(dest="action")

    customers_list = customers_sub.add_parser("list")
    _add_common_list_flags(customers_list, include_email=True)

    customers_get = customers_sub.add_parser("get")
    customers_get.add_argument("id")

    customers_create = customers_sub.add_parser("create")
    customers_create.add_argument("--email", required=True)
    customers_create.add_argument("--name")
    customers_create.add_argument("--phone")

    charges = subparsers.add_parser("charges")
    charges_sub = charges.add_subparsers(dest="action")

    charges_list = charges_sub.add_parser("list")
    _add_common_list_flags(charges_list, include_customer=True)

    charges_get = charges_sub.add_parser("get")
    charges_get.add_argument("id")

    payments = subparsers.add_parser("payments")
    payments_sub = payments.add_subparsers(dest="action")

    payments_list = payments_sub.add_parser("list")
    _add_common_list_flags(payments_list, include_customer=True)

    payments_get = payments_sub.add_parser("get")
    payments_get.add_argument("id")

    products = subparsers.add_parser("products")
    products_sub = products.add_subparsers(dest="action")

    products_list = products_sub.add_parser("list")
    _add_common_list_flags(products_list)

    products_get = products_sub.add_parser("get")
    products_get.add_argument("id")

    products_create = products_sub.add_parser("create")
    products_create.add_argument("--name", required=True)
    products_create.add_argument("--description")

    prices = subparsers.add_parser("prices")
    prices_sub = prices.add_subparsers(dest="action")

    prices_list = prices_sub.add_parser("list")
    _add_common_list_flags(prices_list, include_product=True)

    prices_create = prices_sub.add_parser("create")
    prices_create.add_argument("--product", required=True)
    prices_create.add_argument("--amount", type=int, required=True)
    prices_create.add_argument("--currency", required=True)
    prices_create.add_argument("--recurring-interval", choices=["month", "year"])

    invoices = subparsers.add_parser("invoices")
    invoices_sub = invoices.add_subparsers(dest="action")

    invoices_list = invoices_sub.add_parser("list")
    _add_common_list_flags(invoices_list, include_customer=True, include_status=True)

    invoices_get = invoices_sub.add_parser("get")
    invoices_get.add_argument("id")

    invoices_create = invoices_sub.add_parser("create")
    invoices_create.add_argument("--customer", required=True)
    invoices_create.add_argument("--auto-advance", action="store_true")

    invoices_send = invoices_sub.add_parser("send")
    invoices_send.add_argument("id")

    invoices_void = invoices_sub.add_parser("void")
    invoices_void.add_argument("id")

    subscriptions = subparsers.add_parser("subscriptions")
    subscriptions_sub = subscriptions.add_subparsers(dest="action")

    subscriptions_list = subscriptions_sub.add_parser("list")
    _add_common_list_flags(subscriptions_list, include_customer=True, include_status=True)

    subscriptions_get = subscriptions_sub.add_parser("get")
    subscriptions_get.add_argument("id")

    subscriptions_create = subscriptions_sub.add_parser("create")
    subscriptions_create.add_argument("--customer", required=True)
    subscriptions_create.add_argument("--price", required=True)

    subscriptions_cancel = subscriptions_sub.add_parser("cancel")
    subscriptions_cancel.add_argument("id")

    subparsers.add_parser("account")
    subparsers.add_parser("balance")
    subparsers.add_parser("test")

    return parser


def _dispatch(args: argparse.Namespace, api_key: str) -> Any:
    if args.resource == "customers":
        if args.action == "list":
            return _request(api_key, "GET", "/customers", query={"limit": args.limit, "email": args.email})
        if args.action == "get":
            return _request(api_key, "GET", f"/customers/{args.id}")
        if args.action == "create":
            return _request(
                api_key,
                "POST",
                "/customers",
                form={"email": args.email, "name": args.name, "phone": args.phone},
            )

    if args.resource == "charges":
        if args.action == "list":
            return _request(api_key, "GET", "/charges", query={"limit": args.limit, "customer": args.customer})
        if args.action == "get":
            return _request(api_key, "GET", f"/charges/{args.id}")

    if args.resource == "payments":
        if args.action == "list":
            return _request(api_key, "GET", "/payment_intents", query={"limit": args.limit, "customer": args.customer})
        if args.action == "get":
            return _request(api_key, "GET", f"/payment_intents/{args.id}")

    if args.resource == "products":
        if args.action == "list":
            return _request(api_key, "GET", "/products", query={"limit": args.limit})
        if args.action == "get":
            return _request(api_key, "GET", f"/products/{args.id}")
        if args.action == "create":
            return _request(
                api_key,
                "POST",
                "/products",
                form={"name": args.name, "description": args.description},
            )

    if args.resource == "prices":
        if args.action == "list":
            return _request(api_key, "GET", "/prices", query={"limit": args.limit, "product": args.product})
        if args.action == "create":
            payload: dict[str, Any] = {
                "product": args.product,
                "unit_amount": args.amount,
                "currency": args.currency.lower(),
            }
            if args.recurring_interval:
                payload["recurring[interval]"] = args.recurring_interval
            return _request(api_key, "POST", "/prices", form=payload)

    if args.resource == "invoices":
        if args.action == "list":
            return _request(
                api_key,
                "GET",
                "/invoices",
                query={"limit": args.limit, "customer": args.customer, "status": args.status},
            )
        if args.action == "get":
            return _request(api_key, "GET", f"/invoices/{args.id}")
        if args.action == "create":
            form: dict[str, Any] = {"customer": args.customer}
            if args.auto_advance:
                form["auto_advance"] = "true"
            return _request(api_key, "POST", "/invoices", form=form)
        if args.action == "send":
            return _request(api_key, "POST", f"/invoices/{args.id}/send", form={})
        if args.action == "void":
            return _request(api_key, "POST", f"/invoices/{args.id}/void", form={})

    if args.resource == "subscriptions":
        if args.action == "list":
            return _request(
                api_key,
                "GET",
                "/subscriptions",
                query={"limit": args.limit, "customer": args.customer, "status": args.status},
            )
        if args.action == "get":
            return _request(api_key, "GET", f"/subscriptions/{args.id}")
        if args.action == "create":
            return _request(
                api_key,
                "POST",
                "/subscriptions",
                form={"customer": args.customer, "items[0][price]": args.price},
            )
        if args.action == "cancel":
            return _request(api_key, "DELETE", f"/subscriptions/{args.id}")

    if args.resource == "account":
        return _request(api_key, "GET", "/account")

    if args.resource == "balance":
        return _request(api_key, "GET", "/balance")

    if args.resource == "test":
        return _request(api_key, "GET", "/account")

    raise RuntimeError(json.dumps({"message": _usage(), "status": 2}))


def main() -> int:
    parser = _build_parser()

    if len(sys.argv) == 1:
        print(_usage())
        return 2

    args = parser.parse_args()

    if not args.resource:
        print(_usage())
        return 2

    use_color = _is_tty() and not args.json

    try:
        api_key = _get_api_key()
        result = _dispatch(args, api_key)
        _print_success(result, use_color=use_color)
        return 0
    except RuntimeError as exc:
        message, status = _unwrap_runtime_error(exc)
        _print_error(message, status=status, use_color=use_color)
        return 1
    except Exception as exc:  # defensive catch for clean JSON errors
        _print_error(str(exc), use_color=use_color)
        return 1


if __name__ == "__main__":
    sys.exit(main())
