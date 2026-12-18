# V5 report: your original design, exactly

## What was wrong
Your `style.css` and `index.html` were already in the project, unchanged. Three other things made the site look different:
1. **The page markup had been changed.**
   - Buttons had been turned into links.
   - The FAQ had 1 question instead of 3 columns × 6.
   - The ring styles were one grid instead of two rows.
   - The footer links were hidden.
   - Each homepage row showed 1 product card instead of 4.
2. **Extra CSS changed the design.** `site-extra.css` changed the "making path" box, the FAQ, image cropping and the hero buttons on desktop.
3. **No pictures.** Pictures only appeared after running a command.

## What changed
- **Homepage, header and footer** now use your `index.html` markup: the same elements, classes and buttons. The texts and pictures still come from the dashboard, so you can still edit everything.
- **Product page** now uses your `singleproduct.html` markup (`<price>`, `<pre>`/`<pi>` spec list, `<pan>`, the "I don't know" size option). It still adds to the bag. "I don't know" is accepted: the bag and the order show "Size to be confirmed".
- **8 homepage product cards**, as in your HTML:
  - 4 under "Engagement favourites", all for the Amelina ring, each with its own main photo (trilogy, solitaire, marquise, pear).
  - 4 under "Fresh from London", for the Valeria ring.
  - They still point to the **2 real products**, so nothing is duplicated in the shop.
  - Manage them in **Dashboard › Homepage product cards**.
- **FAQ**: 3 columns × 6, as in your HTML. That is the same question 18 times. It is placeholder text in your original, so edit it in **Dashboard › FAQs**.
- **Footer**: all 6 links per column, the legal links and the 4 payment icons.
  - Links to pages you haven't written yet show a short "being prepared" notice. Your draft text is never shown.
  - Guide links whose articles don't exist yet open the Journal.
- **Fonts**: the exact Google Fonts link from your HTML.
- **Automatic pictures**: copy your files into `static/images/` and they appear in their original places on the next page load. They never replace an uploaded picture, and a picture you removed is never added back. See README section 7.
- **Phones**: rules for small screens only, so your desktop design is untouched.

## Fix: "Please fix the errors below" when saving a product
- **Cause.** The real reason was shown only next to the field, often far down the page, so the top box said nothing useful.
- **Most likely trigger: the 5 MB picture limit.** Studio and phone ring photos are usually bigger. After a failed save the browser also clears the chosen picture, so it failed again on every retry.
- **Message now.** Every dashboard form lists the exact field and problem at the top, e.g. "**Main image**: Image is too large". When pictures were chosen, it also says to choose them again.
- **Picture limit.** Raised to **15 MB** per picture. An `.env` that still has the old value `5242880` is treated as 15 MB automatically. You can set another value with `MAX_IMAGE_UPLOAD_SIZE` in `.env`.
- **Tests.** 3 new tests cover this: 158 in total, passing on SQLite and PostgreSQL.

## Fix: "Choose at least one attribute for a variable product"
- **Cause.** The shop had no attributes yet, so a variable product had nothing to tick.
- **Ready-made attributes.** `setup_site` now creates **Metal Colour** (your 3 golds) and **Ring Size** (D–Z ½) once, and only if you have no attributes. No variations are ever created automatically.
- **Auto-tick.** If you choose "Variable" and tick nothing, the attributes matching the colours and sizes you ticked are used.
- **Next step.** After saving a variable product, you go straight to "Add variation". It can only be bought once it has variations.
- **Help text.** It now explains the choice: if the price is the same in every colour and size, use **Simple product**. Customers still choose colour and size.

## Fix: gallery only took one photo
- **Cause.** Choosing photos a second time replaced the first choice.
- **Now.** Every choice is added to the list, with previews, a remove (×) button and a count ("5 of 10 photos ready"). Up to 10 per save; save and add more any time.

## Variations now work like WooCommerce
Everything is on the product's own page, in a **Product data** box:
1. Set **Product type** to **Variable product**.
2. **Attributes tab**: tick the values the ring comes in (for example the 3 golds and the sizes you sell). You can type new values (`Platinum | 9K Gold`) or a whole custom attribute (for example Carat); they're added when you save.
3. **Variations tab**: **Generate variations** makes every combination, and **Add manually** adds one.
4. **Bulk actions**: set regular prices, set or remove sale prices, set stock, "Made to order" or "Sell from stock" for all, enable, disable, or remove all.
5. **Each row**: choose its options, then **Edit** to set the SKU, prices, stock, availability, image, description and on/off. The SKU is created automatically if empty, e.g. `3-STONE47-18K-ROSE-GOLD-G`.
6. **Save product** saves everything.

New variations default to **Made to order**, so they can be bought straight away (like WooCommerce's "In stock"). Duplicate combinations and missing prices are explained by name, e.g. "Variation 3 – Regular price: Enter a price". Your existing variable products keep their variations; a migration ticks the values they already use.

Tested in Chrome:
- Ticked 3 golds × 3 sizes, then Generate made 9 variations.
- Bulk-set £1,500 for all, and one variation was set to £1,700.
- Saved, then on edit removed one variation, added one by hand, and saved again.
- The duplicate warning appears.
- On the website, choosing Rose Gold and size G shows £1,700, "Made to order", and adds it to the bag.
- No JavaScript errors.

The automated tests (165 in total) pass on SQLite and PostgreSQL.

## Small differences I kept on purpose
| Your HTML | Now | Why |
|---|---|---|
| BOOK APPOINMENT, ENGANGEMENT RINGS, Acount | BOOK APPOINTMENT, ENGAGEMENT RINGS, Account | Spelling. The button is kept on one line so the layout is the same. |
| ASSHER, EMARALD, Triology, solitaire/oval | ASSCHER, EMERALD, Trilogy, Solitaire/Oval | Spelling and capitals. You can edit these in the dashboard. |
| "5.30pmSun", "Unit 32London" | "5.30pm \| Sun", "Unit 32, London" | Missing spaces. |
| "Choose your stone" button | "Add to Bag" | That button adds the ring to the bag. |
| None | Selected colour shown and highlighted; Reviews section under the product | Shop features from earlier versions. |

## How it was checked
**Side-by-side comparison.** Your `index.html` and the new homepage were rendered in Chrome with the same stand-in picture for every file name:
- At 1280, 1440 and 1920px, all 28 sections have exactly the same position and size, and both pages are 9,125px tall.
- 0.08% of pixels differ, all from the spelling fixes above.
- The product page matches `singleproduct.html` to within about 6px; the clickable colour buttons are the difference.

**Browser clicks:**
- The hero, "See all", "Plan your visit" and footer buttons, the header icons, the product cards, the shapes and search all go to the right pages.
- Choosing Rose Gold with "I don't know" and adding it to the bag works.
- No JavaScript errors.

**Picture detection:**
- Before copying the files, 0 pictures. After copying them and reloading, 99 pictures, all loaded.

**Phone (390px):**
- Nothing wider than the screen; all buttons visible.

**Automated tests:**
- 155 tests pass on SQLite (1 skipped) and on PostgreSQL 16 (3 skipped, SQLite-only backup tests).
- 12 of them are new for this version: the original markup, picture detection, upgrade safety, "I don't know" size and the dashboard.
- `check`: OK. `makemigrations --check`: no changes. `check --deploy`: only the HSTS notice, which you set in `.env` once HTTPS is confirmed.

## Still needs you
- Copy your original image files into `static/images/`. The list of names is in `static/images/PUT-YOUR-IMAGES-HERE.txt`.
- Write the Privacy, Cookies, Terms, Delivery & Returns and Gold for Exchange pages, then tick "Published".
- Replace the 18 placeholder FAQ entries.
- Valeria: SKU, ring sizes and delivery time are not in your HTML (see REPORT-V4.md).
