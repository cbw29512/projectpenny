# How Penny Was Built — Amazon-only affiliate catalog draft

Maker direction: use the existing Amazon Associates account for initial
hardware affiliate revenue. This is a private launch inventory, not a
published catalog, purchasing authorization, verified affiliate link or
claim of earned commissions. Preserve the NucBox-first launch gates in
[MVP](MVP.md).

## Maker-reported initial equipment (2026-11-30)

| ID | Equipment | Status / role | Remaining verification |
|---|---|---|---|
| nucbox-k10 | NucBox K10 mini PC | Reported; Little Brother | Exact manufacturer, configuration and listing |
| rtx-5060-ti | GeForce RTX 5060 Ti | Reported; local inference | Board maker, SKU and VRAM variant (previously reported 16 GB) |
| external-gpu-dock | External GPU docking station | Reported; GPU connection | Exact manufacturer/model and interface |
| open-air-case | Open-air PC/GPU case | Reported | Exact manufacturer/model |
| ethernet-switch | 10-port 2.5 GbE switch | Reported | Exact manufacturer/model, per-port speeds |
| asus-router | ASUS router | Reported | Exact model |
| cable-modem | High-end cable modem | Model and ownership unconfirmed | Exact model; if recommendation, verify ISP support |
| asus-monitor | ASUS 49-inch ultrawide monitor | Reported | Exact model |
| macbook-m1-max | 16-inch MacBook Pro M1 Max, 64 GB | Incoming; Big Brother | Verify delivered configuration; M1 Ultra is Mac Studio, not MacBook |
| logitech-keyboard | Logitech keyboard | Reported | Exact model |
| logitech-mouse | Logitech mouse | Reported | Exact model |

Apple specifications: https://support.apple.com/en-us/111901 and
https://support.apple.com/en-us/111900. Model identification for the incoming
Mac is based on the previously reported purchase configuration, not inspection.

## Catalog contract

For each stable equipment ID, retain category, display name, exact manufacturer
and model, verified variant, use status (in use / incoming / retired /
recommended alternative / unconfirmed), role, verification evidence reference,
Amazon ASIN, Maker-approved Amazon Special Link, link verification date,
and review status. Unknown fields remain null; do not guess ASINs or tags.
Do not represent recommended alternatives as equipment actually used. Include
only sanitized hardware facts; never publish addresses, network details,
serial numbers, credentials, hostnames or private purchase documents.

Amazon Associates tracking ID and website registration remain unconfirmed.
Do not activate links until the Maker supplies and reviews them. Initial
website should use text links, avoid scraped Amazon product imagery or
unverified prices, and display the required Associates statement and clear
near-link disclosures. Recheck current Amazon operating agreement and linking
rules before launch. Do not treat click counts or estimated commission as
earnings. Reconcile actual settled commission and reversals using existing
financial evidence workflows; no new ledger.

## Planned build-guide pages

Little Brother hardware and local inference; Big Brother hardware and agent
setup; external GPU setup; home networking and workstation. Separate free
software documentation from affiliate hardware recommendations. Publish only
tested claims, measured benchmarks and reviewed guides. No website change
or deployment is authorized by this inventory.
