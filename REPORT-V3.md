# H Diamond Jewellery: V3 report

V3 is an upgrade of the V2 project you supplied (same structure, same database). Nothing was removed.

## What I checked first
- **Existing tests:** all 107 pass before any change.
- **Fake data:** none. The setup command never creates customers, orders, payments, reviews or appointments, and `purge_demo_data` (for sample data left by older versions) only lists records unless you add `--confirm`.
- **Already in place in V2, kept as they were:** simple/variable products, attributes, variations, gallery, review workflow, homepage builder, page texts, CSS drafts and revisions, the 19-colour dashboard theme, and password change and reset.

## Features added
| Requirement | What was added |
|---|---|
| Review photos | Customers can attach an optional photo (JPG, PNG or WebP, up to 5 MB, real image files only) with a preview before sending. It stays hidden until the review is approved. Staff see it in the dashboard, and staff-entered reviews can include one. The file is deleted with the review. |
| Variation description | New optional field. It appears on the product page when a customer picks that option. |
| Featured gallery image | Tick "Featured" on one gallery picture. It is shown first on product cards and the product page, and only one can be featured. |
| Reorder gallery | Drag and drop, or arrow buttons. The order is saved when you click Save. |
| Image preview before saving | Every image field in the dashboard now shows a preview (the gallery already had one). |
| Custom CSS reset | "Reset" removes the custom CSS for that page type and shows your original design. The old CSS is kept under "Earlier versions", so a reset can be undone. |
| Separate CSS scopes | Bag and checkout are now separate, and wishlist has its own scope. |
| Editable page texts | Sign-in, create-account and wishlist pages are now editable in "Page headings & texts". |
| Confirmation dialog | Replaces the plain browser pop-up. |
| Loading spinners | Buttons show a spinner while a form saves, which also prevents double submission. |
| Styled dropdowns | Dropdowns in the dashboard now match its design. |
| Phone layout fixes | The dashboard product page no longer overflows the screen. On the website, the hero buttons and the "Shape is the first decision" heading are fixed (`responsive.css`, phone/tablet only). |

## Existing problems fixed
1. **Your original CSS had been edited in V2.** Nothing was deleted, but 19 selectors and one path were added. `style.css` and `style2.css` are now restored **byte-for-byte**, and those additions live in `original-overrides.css`. A test checks the fingerprints of `style.css`, `style2.css` and `file.js`.
2. **The ring-style tiles never appeared.** `file.js` animates them twice, and the second animation starts from invisible. This also happens on the original HTML site, which I tested in a browser. `animation-fixes.js` removes only the duplicate. `file.js` itself is unchanged.
3. **GSAP came from a CDN.** The same version (3.12.5) is now bundled locally.
4. **Deployment would have failed once the original CSS was restored.** The original CSS refers to `hero.avif` next to the CSS file, and production `collectstatic` stops on missing files. A tolerant WhiteNoise storage (`config/storage.py`) now logs a warning instead.

## Database changes (additive only)
| Migration | Change |
|---|---|
| `products 0004` | Adds `ProductVariation.description`, `ProductImage.is_featured` (featured images sort first) and `Review.photo`. |
| `website 0005` | Adds new choices: the checkout and wishlist CSS scopes, and the login, register and wishlist page texts. |
| `website 0006` | Copies existing "Bag & checkout" CSS to the new Checkout entry. Nothing is overwritten or deleted. |

## Tests actually run (4 December 2026)
| What | Result |
|---|---|
| SQLite | **127 passed**, 1 skipped (a PostgreSQL-only check) |
| PostgreSQL 16 | **125 passed**, 3 skipped (the SQLite-file backup and old-database import, which are SQLite-only by design) |
| New tests | **21**: review photos, variation description, featured/reorder gallery, CSS reset and scopes plus the migration copy, editable texts, original-file fingerprints, responsive rules are mobile-only, dialog and loading state, and no records created by visiting pages |
| Django checks | `check` found no issues. `makemigrations --check` found no missing migrations. `check --deploy` gives only the expected HSTS note (set it after HTTPS works). |
| Production static files | `collectstatic` with production settings succeeded (148 files). |
| Browser check (Chrome) | Desktop 1440px, tablet 820px and phone 390px. No sideways overflow, no JavaScript errors. All 20 animated homepage elements appear after scrolling. The confirmation dialog, the variation picker and the gallery controls work. |

The tests used temporary databases and temporary image folders, all deleted afterwards. No records were added to your project.

## Remaining limitations
- **Your photos are not in the ZIP** (it had none). Copy them into `static/images/`, then run `python manage.py setup_site --attach-images`. On PythonAnywhere also run `collectstatic`.
- **Payments:** only Cash on Delivery. Card payments need a provider account such as Stripe.
- **HSTS:** turn it on only after HTTPS works on every page.
- **Email:** emails print to the console until you add SMTP details to `.env`.

## Run locally
- **Windows:** double-click `START-WINDOWS.bat`.
- **Mac/Linux:** run `./start-mac-linux.sh`.

Both scripts install requirements, migrate and ask you to create your admin login. Then open http://127.0.0.1:8000/dashboard/

## Deploy online
See the README:
- "Upgrading your live V2 site to V3" if you are already running V2 (PythonAnywhere).
- Section 5 for a new server.
