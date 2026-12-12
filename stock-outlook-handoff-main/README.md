# Stock Outlook demo

Stock Outlook is an operational inventory report for viewing stock, pending issues, usage, upcoming supply, and projected shortages. This offline demo starts with eight fictional products and shows how the report can work before connecting it to Odoo.

## Run locally

Requires **Python 3.10 or newer**. The app uses the Python standard library. Open the launcher for your platform:

| Platform | Launcher | Terminal alternative |
|---|---|---|
| macOS | `Open Stock Outlook Demo.command` | `python3 App/app.py` |
| Windows | `Open Stock Outlook Demo.cmd` | `py -3 App\app.py` |

The launcher opens **http://127.0.0.1:4192/**. Keep its terminal window open while using the app. If the port is busy, pass `--port 4193`. Use `--no-browser` to start the server without opening a tab.

The first launch creates a synthetic snapshot dated that day in `.demo-state/demo.sqlite`. The same directory holds this checkout’s planner inputs and Excel exports. Close the app and move the `.demo-state` folder aside to start with fresh sample data. For an isolated run, set `STOCK_OUTLOOK_DEMO_HOME` to an empty writable directory before launch.

## Walk through the report

1. Start in **Consumables** and open **Heat-resistant work gloves**. The item has 30 pairs on hand, 6 reserved, 4 pending issue, and 26 free at the start of the forecast.
2. Expand the PO and PR cells. The sample includes one upcoming PO, two PR stages, and a separate issue request in the item detail. The chart compares a locally confirmed 12-pair receipt with the forecast that also includes the remaining dated ERP supply.
3. Switch to **Non-consumable materials** to see fictional RM, FG, SFG, and FA items. Choose **All materials** to see both groups together. Change the history or outlook window and export the current filtered queue to Excel. The filename and View tab identify the export as demo data.

See [the Odoo implementation guide](ODOO_IMPLEMENTATION.md) for source mappings, calculation rules, and reconciliation steps.
