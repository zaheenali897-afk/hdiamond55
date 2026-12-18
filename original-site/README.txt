Your original website files (unchanged copies).

index.html and singleproduct.html are the SOURCE OF TRUTH for the starting product catalogue:
`python manage.py import_original_products` reads the product cards from these two files.
Don't edit them to add products. Add new products in the dashboard instead.

The live site uses the same CSS/JS files from static/css/ and static/js/ (also unchanged).
