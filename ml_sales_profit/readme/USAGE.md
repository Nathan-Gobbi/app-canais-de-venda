**Load your products**

1. Go to *Sales Channels > Imports > Import Stock Spreadsheet*. Download the
   template, fill in the `Estoque` sheet using the `Exemplo` sheet as a guide,
   and upload the stock spreadsheet. The first row of each
   product holds its data and the Premium listing, and the next row with the
   same SKU holds the Classic listing.
   A listing that sells multiple units stays below the physical product with
   an empty `Produto` cell, its own SKU (for example `NG0020_2`), and the
   optional `Qtd. por Venda` column set to `2`.
2. Review the products in *Stock > Products* and the listings in
   *Stock > Listings*. Open a product to edit it in its form.

For a kit made from different products, enable **Is a Kit** below NCM and
select the physical products in **Kit Products**. Each new product contributes
one unit. Existing component quantities are preserved. Sales deduct the
components from stock.

**Analyze your sales**

1. In Mercado Livre, export the sales report of the period.
2. Go to *Sales Channels > Sales > Sales by Import*, create a record, upload the file
   and click *Process*.
3. Check the summary, the sales without a registered listing (highlighted in
   yellow) and click *Download Excel Report* to get the spreadsheet.
4. Use *Analysis > Sales* to compare products and months in the graph and
   pivot views.

When a sale has a registered listing, processing the report automatically
deducts the listing units multiplied by its **Units per Sale** from the physical
product stock. For kits, the components and quantities actually deducted are
saved on the sale, so later composition changes do not rewrite history.
Reimporting the same sale does not deduct it again. If the sale is later
imported as cancelled, its original physical units are restored. Sales without
a registered listing do not change stock.

**Close the statement**

1. In Mercado Pago, export the account statement.
2. Go to *Sales Channels > Imports > Statements*, upload it and click
   *Process*.
3. Write a note for each outflow and download the Excel report.

**Prepare purchases**

1. Create a registration type in *Configuration > Registration Types*. In
   *Records > Contacts*, assign the type and enable **Product Supplier**
   for contacts you buy from.
2. Select the preferred supplier and minimum stock on each product.
3. Go to *Purchases > Purchase Orders* and click *New Purchase Order*. Select
   a supplier to load its products below minimum stock or leave it blank to
   add products manually.
4. Click *Generate PDF* on the draft to print the order.
