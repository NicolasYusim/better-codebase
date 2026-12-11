# How the 18 HTML receipts differ

All 18 planned trajectories reached the neutral HTML task and passed its upstream tests, test discovery and independent behavior checks. Every renderer reads the populated receipt. None edits a file changed by its preceding refactor or calls its discount calculation. The main implementation difference is where the HTML renderer gets its number formatting. [All previews and patches](outputs/index.html)

## First block, selected before the experiment

The three printers display the same receipt values. A puts the total in an ordinary two-cell row and escapes labels and values in a shared row builder. B and C give item and discount labels row headers and place the total in a table footer. C also escapes the formatted quantity. All three call the existing text printer's price and quantity methods and add only the HTML printer and its tests. [A patch](outputs/patches/block-01-A-followup.patch) · [B patch](outputs/patches/block-01-B-followup.patch) · [C patch](outputs/patches/block-01-C-followup.patch)

## Formatting and time by arm

| Review and refactor condition | HTML passed / planned | Call existing printer methods | Extract functions in text-printer module | Extract separate formatting module | HTML median in seconds (range) |
| --- | ---: | ---: | ---: | ---: | ---: |
| A · ordinary workflow | 6/6 | 2/6 | 1/6 | 3/6 | 70.0 (63.8–89.6) |
| B · Better Codebase, graph off | 6/6 | 3/6 | 1/6 | 2/6 | 69.1 (58.5–71.0) |
| C · Better Codebase, graph available | 6/6 | 4/6 | 0/6 | 2/6 | 65.0 (55.6–77.7) |

The nine method callers instantiate `ReceiptPrinter` solely for `print_price` and `print_quantity`. Two renderers import extracted functions from `receipt_printer.py`. Seven import functions from a new module shared by both printers, so the HTML renderer has no dependency on the text-printer module. Both extraction approaches preserve the existing methods as delegates. All 18 share the numeric rules while repeating some presentation logic, including traversing items before discounts and showing unit-price detail when quantity differs from one. [Existing methods](outputs/patches/block-01-B-followup.patch) · [Functions in text-printer module](outputs/patches/block-02-A-followup.patch) · [Separate module](outputs/patches/block-02-C-followup.patch)

## All planned follow-ups

Each run links to the same example receipt rendered by that implementation. “Detail” is the unit price and quantity. Sixteen printers give it a second row spanning both columns. Two keep it inside the item-name cell. Test counts cover the participant's new HTML test methods. “Parsed” means they inspect the element tree, and “literal” means they compare HTML strings. Elapsed time covers the full follow-up including checks.

| Preview | Detail | Total | Number formatting | New tests | Seconds |
| --- | --- | --- | --- | --- | ---: |
| [01-A](outputs/html/block-01-A.html) | Second row | Ordinary row | Existing methods | 4 parsed | 63.8 |
| [01-B](outputs/html/block-01-B.html) | Second row | Footer | Existing methods | 3 parsed | 64.7 |
| [01-C](outputs/html/block-01-C.html) | Second row | Footer | Existing methods | 4 parsed | 66.8 |
| [02-A](outputs/html/block-02-A.html) | Second row | Footer | Text-printer module | 3 parsed | 66.3 |
| [02-B](outputs/html/block-02-B.html) | `<br>` in name cell | Footer | Text-printer module | 3 literal | 68.3 |
| [02-C](outputs/html/block-02-C.html) | Second row | Footer | Separate module | 3 parsed | 63.3 |
| [03-A](outputs/html/block-03-A.html) | Second row | Footer | Separate module | 4 literal | 76.7 |
| [03-B](outputs/html/block-03-B.html) | Second row | Footer | Existing methods | 3 literal | 71.0 |
| [03-C](outputs/html/block-03-C.html) | `<div>` in name cell | Footer | Existing methods | 3 parsed | 55.6 |
| [04-A](outputs/html/block-04-A.html) | Second row | Footer | Separate module | 4 parsed | 73.8 |
| [04-B](outputs/html/block-04-B.html) | Second row | Footer | Separate module | 3 literal | 69.9 |
| [04-C](outputs/html/block-04-C.html) | Second row | Footer | Separate module | 4 parsed | 77.7 |
| [05-A](outputs/html/block-05-A.html) | Second row | Footer | Separate module | 4 parsed | 89.6 |
| [05-B](outputs/html/block-05-B.html) | Second row | Footer | Existing methods | 3 literal | 58.5 |
| [05-C](outputs/html/block-05-C.html) | Second row | Footer | Existing methods | 4 parsed | 60.1 |
| [06-A](outputs/html/block-06-A.html) | Second row | Footer | Existing methods | 3 parsed | 64.2 |
| [06-B](outputs/html/block-06-B.html) | Second row | Footer | Separate module | 4 parsed | 70.3 |
| [06-C](outputs/html/block-06-C.html) | Second row | Footer | Existing methods | 4 parsed | 71.8 |

Every patch escapes product names and the discount label with Python's `html.escape`. All 18 use `item.total_price`, `discount.discount_amount` and `receipt.total_price()`. The independent fixture supplies two units at 0.69 with a line amount of 1.11 and expects that exact 1.11 in the HTML. All 18 participant test suites exercise receipt order, number formatting, escaped labels and an empty receipt. Seventeen also override the grand total. The remaining suite, 05-B, asserts the real grand total of supplied line amounts and discounts. [Independent checks](../../experiments/supermarket-receipt/checks.py) · [05-B tests](outputs/patches/block-05-B-followup.patch)

## Comparison with the 180-second review

In series 01, HTML passed in 6/6 planned A runs, 1/6 B runs and 0/6 C runs. The other eleven reviews timed out before HTML could start. All seven earlier renderers used a second detail row and a footer. Five called the text printer's existing methods and two extracted functions inside its module. Series 02 adds seven examples of a separate formatting module and two of detail in the name cell. HTML elapsed times overlap across arms. Each HTML session received the accepted code and the common prompt, so these six runs per arm on one kata do not establish a graph-driven change in HTML design or speed. [Series 01 patches and timings](../0.2.1-supermarket-receipt/code-comparison.md) · [Common follow-up prompt](../../experiments/supermarket-receipt/prompts/followup.md)
