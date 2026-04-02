# stripe-cli

Lightweight Stripe API CLI wrapper — pure Python, no dependencies.

## Features

- **Zero dependencies** — stdlib only (`urllib.request`, `json`, `subprocess`)
- **JSON output** — pipe-friendly, agent-friendly
- **Keychain integration** — macOS keychain with env var override
- **Full coverage** — customers, charges, payments, products, prices, invoices, subscriptions, account, balance

## Install

```bash
git clone https://github.com/dahifi/stripe-cli.git
cd stripe-cli
chmod +x stripe
```

## Auth

Set your Stripe secret key via environment variable:

```bash
export STRIPE_SECRET_KEY=sk_live_...
```

Or store it in macOS keychain (default: `zephyr.keychain-db`, service `openclaw/stripe/secret_key`, account `gateway`). Env var takes precedence.

## Usage

```bash
# Verify connection
./stripe test

# List customers
./stripe customers list --limit 10

# Get customer details
./stripe customers get cus_abc123

# Create a customer
./stripe customers create --email alice@example.com --name "Alice"

# List charges
./stripe charges list --limit 5

# List payment intents
./stripe payments list --customer cus_abc123

# Products & prices
./stripe products list
./stripe products create --name "Consulting" --description "Hourly consulting"
./stripe prices create --product prod_abc --amount 15000 --currency usd
./stripe prices create --product prod_abc --amount 9900 --currency usd --recurring-interval month

# Invoices
./stripe invoices list --status open
./stripe invoices create --customer cus_abc123 --auto-advance
./stripe invoices send inv_abc123
./stripe invoices void inv_abc123

# Subscriptions
./stripe subscriptions list --customer cus_abc123
./stripe subscriptions create --customer cus_abc123 --price price_abc
./stripe subscriptions cancel sub_abc123

# Account & balance
./stripe account
./stripe balance
```

## Output

Human-readable with ANSI colors when stdout is a TTY. Clean JSON when piped or with `--json`:

```bash
./stripe customers list --json | jq '.data[].email'
```

Errors return structured JSON:

```json
{"success": false, "error": "No such customer: 'cus_invalid'", "status": 404}
```

## Keychain Customization

Edit the constants at the top of `stripe-cli.py` to point at a different keychain:

```python
KEYCHAIN = os.path.expanduser("~/Library/Keychains/your.keychain-db")
KEYCHAIN_SERVICE = "your/stripe/key"
KEYCHAIN_ACCOUNT = "your-account"
```

## License

MIT
