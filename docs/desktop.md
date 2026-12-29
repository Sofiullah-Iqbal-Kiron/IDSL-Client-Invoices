# Desktop guide

New to IDSL Invoices? Follow [your first invoice](getting-started.md) in an empty workspace. For command-line workflows, see [headless invoicing](automation.md).

## Dashboard

The app opens here. Search invoices or filter by client, issue year, quarter, month and payment status. **Filters** adds date and amount ranges. The counters show matching invoices and the clients billed on them. Use the crossed funnel to clear all filters.

- **Total billed**, **Collected** and **Outstanding** use current invoice balances. **Overdue** is the portion of outstanding past its due date. Select a segment of the payment ring or its label to filter by status. Select it again to clear that choice.
- Switch between **Billing** and **Profit**, then compare clients, months, quarters or years. Payments count toward the original issue period. Hover for exact values, toggle legend entries, or select a group and choose **View invoices** to open its PDFs.
- **Top clients** ranks up to five clients by the selected amount. Select a name to filter the dashboard. In **Invoices**, choose **Due in 7 days**, **Overdue** or **Highest balance** to plan follow-up. Click an invoice number to open it.
- Only invoices with recorded costs contribute to either profit figure. Select **Costs recorded** to review the matching invoices in **Costs & profit**. **Hide costs** removes the private cards, profit chart and private ranking options from the dashboard. The app remembers this choice on this device. The private report remains available from the sidebar.

![Quarterly profit, client rankings and recent invoices using fictional data](images/dashboard-profit.png)

## Personalize the app

Open **Settings > Appearance**. Choose **Light**, **Dark** or **System** to follow your desktop. Select Ocean, Graphite, Forest, Plum or Ember for a live preview. **Save settings** remembers your choice on this device. **Cancel** restores the previous appearance.

![Appearance controls with five theme previews](images/appearance.png)

Each theme uses IDSL's color or on-dark logo, Manrope for interface text and Noto Sans Mono for invoice numbers. The app always displays PDF pages on white paper. Changing your theme leaves saved invoices, seals, printed colors and payment details untouched.

On Linux, **Add to app menu** creates a launcher with the full-color IDSL symbol for your user account. Run it again after moving the installation. On Ubuntu, open IDSL Invoices from the app menu to pin it to the dock.

## Enter values and choose dates

Press Tab to move between fields. The clear button appears when a field contains editable text. Undo restores a cleared value. In dropdowns, a checkmark identifies the current choice. Use the arrow keys to change it.

Enter numbers without currency symbols. The **BDT** or **%** label shows the unit. Choosing **Percentage** changes the discount unit immediately. Invalid values have a red outline. Hover over the field for a hint.

![Line item with quantity, rate, notes and a live total](images/fields.png)

Type a date directly, click the calendar icon or press **Alt+Down**. Select the month or year heading to jump between periods. The arrows move through months, years or groups of years. **Today** selects the current date.

![Ocean date picker in dark mode](images/calendar.png)

Use arrow keys to move between days, Page Up and Page Down to change months, and Enter to select. Escape closes the calendar without applying a date. Click a checkbox or its label to toggle it, or use Tab and Space. A muted checkmark indicates a setting that is currently locked.

## Set up billing

Open **Settings** to review the company, contact and payment fields. Enable **Include payment details on official PDFs** only after checking the account information. Private settings are saved in the selected workspace. A redacted invoice still contains its client, line items, notes and amounts.

Choose **Clients > New client**. Use a stable client ID such as `example-studio` for its folder. The name, address, phone, email, website, attention line and tax ID remain editable. Changing a profile affects future renders of that client's invoices. Existing PDFs change only when you save or regenerate them.

![Client cards with balances and actions](images/clients.png)

## Browse and search

Invoices and Clients each remember your choice of **List**, **Grid** or **Charts**. Invoices retain the current search, order and filters when you switch views. Click a table heading or the sort icon beside the result count. In Clients, sort by name, balance, total billed, invoice count or most recent invoice.

![Sortable invoice list and payment states](images/list.png)

Search ignores capitalization. Combine terms to require every match. Use quotes for phrases and a leading minus to exclude a term.

| Search | Result |
| --- | --- |
| `"cloud hosting" -backup` | Records containing the phrase, excluding backup |
| `client:studio item:server` | Server bills for clients whose name or ID contains studio |
| `period:"January 2027" -status:paid` | January bills that still have an unpaid or partial status |
| `project:portal ref:42` | Portal work with 42 in the reference |
| `contact:accounts address:dhaka` | Matching contact and address in either directory |

Both directories support `client`, `contact` and `address`. Invoices also support `invoice`, `project`, `period`, `ref`, `status`, `item`, `note`, `date` and `amount`.

- Choose a client, issue year or month and status. **Overdue** includes positive balances past the due date.
- Open **Filters** to limit issue, due or payment dates and total, outstanding or collected BDT. Enable either date boundary. Ranges include both endpoints and combine with the issue month.
- The four summary amounts, PDF navigation and exports follow the visible results. Use the crossed-out funnel to reset filtering.
- In **Clients**, choose Outstanding, Overdue, Settled or No invoices. **Invoices** on a client opens their history.

Right-click an invoice or client for actions. With a row or card focused, press **Shift+F10** or the Menu key. Use the arrow keys and Enter to choose an action. Escape closes the menu.

![Invoice actions in Plum dark mode](images/actions.png)

## Analyze invoices and clients

Select **Charts** beside **List** and **Grid**.

- **Invoices** starts with monthly results. Search or filter by client, issue year, month, payment status, dates or amount. Selecting **Overdue** limits the chart to overdue invoices.
- **Clients** starts with a comparison of matching profiles. Choose an issue year and client, or right-click a client and choose **Chart history**. The status filter selects clients using their history in the chosen year. For example, **Overdue** includes all bills in that year for each client with an overdue balance.

![Monthly line graph with fictional invoices](images/billing-trends.png)

**Total billed** includes discounts and VAT. **Collected** includes partial payments. **Outstanding** is the unpaid balance. **Overdue** is the part of outstanding past its due date. For example, if BDT 700 has been paid on a BDT 1,000 invoice, the remaining BDT 300 becomes overdue the day after the due date.

**By client** ranks clients by name or any amount. **Monthly**, **Quarterly** and **Yearly** group invoices by issue date and show payments and balances as they stand today. Q1 covers January through March. A payment received later updates the original issue period. The side panel compares consecutive calendar periods. Lines break over periods without matches.

![Client comparison using fictional balances](images/client-billing.png)

- Switch between **Columns** and **Lines** for time trends. Click a legend item to hide or restore a series. The dashed overdue line helps distinguish overlapping balances.
- **Rates** shows collected as a percentage of billed, and overdue as a percentage of outstanding. A zero denominator shows **N/A**.
- Hover for exact values. Select a group, then choose **View invoices** or press Enter to open its PDFs. Left and Right move between invoices. Close the reader to return to the chart.
- The top cards, printing and exports cover the filtered results. Selecting one chart group changes the detail panel and reader only. Private expenses and profits stay in **Costs & profit**.

## Create and edit

Select **New invoice** or use the three dots on an existing invoice and choose **Edit invoice**. The app suggests the next number for the issue year. Check the issue date, due date, payment terms, engagement and billing period.

Invoice numbers must be unique across every client in the workspace. The sequence restarts each year. For example, `INV-2027-1` and `inv-2027-0001` refer to the same number. Use the refresh icon in the number field for a fresh suggestion. A number becomes reserved on save. If two windows choose it, only the first save succeeds.

Editing an invoice may retain its original number. If a manually imported file creates a duplicate, both records remain visible. Open the issues notice to identify the folders, then assign a new number to one invoice before regenerating.

![Editing a fictional invoice with its A4 preview](images/editor.png)

1. Add line items with a rate and quantity. Optional descriptions, section headings, categories, units and detail lines appear in the PDF. Use the arrows to reorder items.
2. Enter VAT and a fixed or percentage discount. **Match VAT** applies an equal discount after VAT. Give a negotiated reduction a descriptive label such as *Settlement discount*.
3. Review status, notes, amount in words and payment details. **Preview** shows the full PDF. On narrow screens the side preview hides automatically.
4. Choose **Save invoice** to write the JSON and PDF together. Moving a bill to another client or number requires confirmation. Use **Duplicate** to retain the original.

For recurring bills, choose **Repeat next month** from the invoice menu. This works with monthly periods such as `January 2027`. It advances the issue date and billing month, preserves the payment window, adjusts recognized service dates and clears the payment and PO reference. Review free-text dates, rates and discounts before saving.

## Track private IDSL costs

Open an invoice's menu and choose **IDSL costs**. Give each expense a description and amount, then choose **Save costs**. This updates only the private ledger. In the invoice editor, **IDSL costs > Apply to draft** keeps the entries with your unsaved changes until you save the invoice. Copies and monthly repeats start without recorded costs.

Open **Costs & profit** in the sidebar (**IDSL costs** in compact windows). It stays in the main window and keeps its filters and chart choices between visits. Enter from **Invoices** to use the register results, or choose **Costs recorded** on the dashboard to review that selection. Switch to **All invoices** to include the full workspace. Report filters leave the register alone.

- Press **Ctrl+F** (Command+F on macOS) to search. Combine invoice search terms with private fields such as `expense:"server rental" -status:paid`, `cost:1530`, `billed:1352`, `collected:-530` or `coverage:pending`. Hover over an invoice's cost to see its expense items.
- Choose a client, payment status or result. Use **Collected loss** to find invoices where payments fall short of costs. **Filters** combines an issue, due or payment date range with an inclusive BDT range. Both profit fields accept negative bounds.
- Click a column heading to sort or reverse it. **Sort by** also covers invoice totals, amounts collected, balances and payment dates. Missing values sort last.
- **Group by** client, issue month, quarter or year, billing period, project, payment status, cost status or either profit result. Each heading shows costs recorded over matching invoices and the three subtotals. Click it to collapse the rows without changing totals.
- Use **Missing costs only** to find gaps. A named expense of 0 confirms zero cost. An empty expense list stays pending and contributes nothing to cost or profit totals. The reset button restores the original invoice results.

![Private dashboard using fictional invoices and costs](images/profit.png)

| Figure | Calculation |
| --- | --- |
| IDSL cost | Sum of the invoice's expense items |
| Billed profit | Final invoice total after discounts and VAT, less IDSL cost |
| Collected profit | Payments received so far, less IDSL cost |

For a BDT 2,882 bill, expenses of BDT 1,500 and BDT 30 leave BDT 1,352 in billed profit. If BDT 1,000 has been collected, collected profit is BDT -530. At full payment both figures are BDT 1,352. These calculations include only the costs entered in the app.

The ledger lives in `outs/idsl-costs.private.json`, outside client folders. Costs and profit stay out of invoice JSON, PDFs, print jobs, CSV reports and filtered PDF archives. Keep the ledger and full workspace backups internal.

## Analyze costs and profit

Open **Costs & profit > Charts**. The search, client, issue year, status and range filters apply to both the invoice table and charts. The three cards at the top summarize all matches. The side panel shows the selected group.

| Question | What to select |
| --- | --- |
| Which clients generate the most collected profit? | **By client > Amounts**, then **Highest collected profit** |
| How did one client's costs change? | Choose the client, then **Monthly > Lines**. Click the profit legend entries to isolate costs. |
| Which quarters ran at a loss? | **Quarterly > Amounts > Columns**. Compare profit bars against zero. |
| How do margins compare across years? | Choose **All years**, then **Yearly > Margins**. |
| Where are expenses missing? | Choose **Coverage**. In **By client**, sort by **Most pending**. |

![Monthly expense and profit trends using fictional records](images/trends.png)

Periods follow invoice **issue dates**. Q1 covers January through March. Collected profit includes payments received so far on those invoices, even if paid later. Only periods with matching invoices appear. Lines break across gaps. **Change vs** compares BDT totals with the immediately preceding calendar period when every matching invoice in both periods has recorded costs.

![Quarterly comparisons in the Forest dark theme](images/quarters.png)

**Margins** divides each group's billed or collected profit by the corresponding billed or collected amount, using only invoices with recorded costs. Zero revenue shows **N/A**. **Coverage** counts invoices with recorded and pending costs, including confirmed zero costs as recorded. It opens by default when no matching invoices have costs.

![Client margins in the Plum dark theme](images/client-margins.png)

Hover for exact figures. Click a group or use Left and Right to select it. Use Page Up and Page Down for longer histories. Press Enter or choose **View invoices** to review or edit the group's expenses. Choose **Back to charts** to see the updated results. Keep screenshots of live reports private.

## Share an invoice on WhatsApp

1. Choose **Share via WhatsApp** from an invoice menu or **WhatsApp** in the PDF reader. Review the recipient and preview the saved PDF. If the PDF is missing or incorrect, close the dialog and review the invoice before choosing **Regenerate PDF**.
2. Check the number beside the client name. For a regular client, **Edit number** saves a separate **WhatsApp** number that stays off the invoice. **Phone** is the fallback. Enter a local Bangladeshi mobile number starting with `01` or use `+` and the country code. If an invoice uses a separate contact, verify that contact in the invoice source. Changing the folder profile cannot correct an invoice-specific override.
3. Choose **Open WhatsApp**. The app copies this PDF to your clipboard and opens the saved number through [WhatsApp click to chat](https://faq.whatsapp.com/5913398998672934). The link contains only the recipient's number.
4. Paste in WhatsApp Desktop or Web. If pasting a file is unavailable, drag the PDF tile into the chat or use the folder button and attach the file as a document. Verify the recipient, file name and preview before pressing **Send** in WhatsApp.

![Sharing a fictional client's invoice](images/whatsapp.png)

The app never sends automatically. **Copy PDF** copies the same file again. Clipboard history may retain the file reference.

## Print one or more invoices

- For one invoice, choose **Print invoice** from its menu or use the printer icon in its PDF preview.
- For a batch, filter or sort **Invoices**, then choose **Print** or press **Ctrl+P** (Command+P on macOS). Check the invoices you want or choose **Select all**. **Continue to print** opens one print dialog.
- To preselect rows or cards, hold Ctrl (Command on macOS) while clicking, or Shift for a range. The selection carries over between list and grid. Right-click a selected invoice for **Print selected**.

![Print selection with fictional clients](images/print.png)

Pages follow the displayed order, with each invoice starting on a new page. A print range applies across the entire job. The app uses saved PDFs when available and renders missing ones in memory. Regenerate unreadable PDFs before retrying. Check single-sided printing when the job includes different clients.

## Payments and PDFs

Choose **Record payment** to prepare a paid receipt. For an advance, select **Partial**, enter the cumulative amount received and optionally select **Payment date**. When settled, select **Paid**, check the final payment date and receipt note, then save. Existing custom notes carry forward, so remove any obsolete payment instructions. The app stores one cumulative amount and one date.

Open an invoice to read its saved PDF. Left and Right move between filtered invoices. Page controls navigate a multi-page document. Print or save a copy with the toolbar. **Regenerate PDF** uses the current client and issuer settings and preserves the invoice JSON.

**Export** produces a filtered CSV report or a ZIP of saved PDFs. Regenerate missing PDFs before exporting a batch. Preview, printing, PDF export and WhatsApp check saved PDF metadata against the expected client and invoice number. If a check fails, inspect both the profile and the invoice before regenerating. Exported files can contain personal and payment information.

## Backups and recovery

1. Choose **Back up** and save outside `outs/`. The ZIP contains client files, the private cost ledger and any private issuer settings. It is unencrypted.
2. To restore, extract a trusted backup into an empty folder. Choose that folder in **Settings > Browse** and save. Check the records before retiring the old folder.
3. Use **Refresh** after external changes. Open an issues notice to identify unreadable records. If a save reports a conflict, reopen the invoice and apply your changes to the current version.

Use Ctrl+N to start an invoice, Ctrl+F to search and Ctrl+S to save. Use Command on macOS. Press Return to open the selected invoice and Escape to dismiss a dialog.
