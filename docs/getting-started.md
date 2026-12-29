# Your first invoice

Use the desktop app to create a fictional bill, check its PDF and record a payment. You can complete the walkthrough without entering any bank details.

## 1. Open a workspace

Launch **IDSL Invoices** or run `uv run idsl-invoices` from the repository. In **Settings**, check the workspace folder. To practice, choose **Browse**, select an empty folder outside the repository, then **Save settings**. The app remembers this location.

If you already use the original CLI, choose the parent folder containing `outs/` and `config/`. Check the invoice count and open a saved PDF before making changes. **Back up** creates a private ZIP. Existing records remain in their original folders.

## 2. Check the issuer

Review the **Company**, **Contact** and **Payment** tabs. Leave **Include payment details on official PDFs** off for practice. Enabling it adds the saved payment information to eligible PDFs. Keep real payment data in your private workspace.

## 3. Create an example client

Choose **Clients > New client**. Enter `Example Studio` and use `example-studio` as the client ID. Add an address if needed. Save the client. The ID becomes the folder name and stays fixed when you edit the display name.

## 4. Preview and save

Choose **New invoice** on that client's card. Keep the suggested invoice number, then choose the issue date, due date and billing period. Add an item named `Managed hosting` with quantity `1` and rate `2500`. Leave VAT and discounts at zero.

Check the client, service dates and BDT 2,500.00 total in the preview. Use **Preview** for a larger view. Choose **Save invoice** to write the JSON and PDF. A new number is reserved only when saved. If someone else has used it, request the next suggestion.

![Invoice editor with a fictional client and live PDF](images/editor.png)

## 5. Record a payment and an expense

In **Invoices**, open the invoice menu and choose **Record payment**. Select **Partial**, enter `1000`, check the date if known and save. The remaining balance is BDT 1,500.00.

Choose **IDSL costs** from the invoice menu. Add `Hosting provider` for `900` and save. The dashboard now shows BDT 1,600.00 billed profit and BDT 100.00 collected profit for this invoice. Filter by the invoice number to isolate it.

After the remaining payment arrives, choose **Paid**, verify the final payment date and save. The PDF becomes a paid receipt. Both profit figures are now BDT 1,600.00. The expense stays in the private ledger.

## 6. Review before sharing

Open the saved PDF and check the recipient and balance. For a real client, choose **WhatsApp** to prepare the file or use **Print invoice**. Do not send the practice document. Switch back to your regular workspace in **Settings** when finished.

## Common questions

| Symptom | Next step |
| --- | --- |
| The dashboard is empty | Clear the filters, check the workspace path and open any workspace issues notice. |
| Changes from the CLI are missing | Choose **Refresh** and reopen the invoice. |
| The PDF belongs to a different client | Review the JSON and profile first. Regenerate only when the source details are correct. |
| Cost or profit shows Pending | Add the actual expenses. Enter a named zero expense only when the cost really was zero. |
| The CLI opens another workspace | Check `IDSL_WORKSPACE`, `IDSL_OUTS_DIR` and the issuer overrides in the [automation guide](automation.md). |
| The Ubuntu launcher points to an old installation | Start the new build and use **Settings > Appearance > Add to app menu** again. |

For keyboard navigation, charts, bulk printing and restoring backups, see the [desktop guide](desktop.md).
