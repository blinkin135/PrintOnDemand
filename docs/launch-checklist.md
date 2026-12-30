# Launch checklist

These steps need a person.

## Before approving a paper design

- [ ] Order the 30 x 72 in matte roll from the draft in Printify.
- [ ] For the simple designs that appeal to young children, sort out the children's product certificate first (see `docs/research.md`).
- [ ] Color it with crayons, colored pencils and washable markers. Is crayon color strong, or does the wax slide? Do markers soak through?
- [ ] Measure the width, and check that it lies flat after a few minutes.
- [ ] Look at faces, hands and edges in the print.
- [ ] Photograph it on a real 6-foot table, partly colored in. Keep at least one photo unedited.
- [ ] Update the listing with what you learned. Once real photos are in, drop the line that says the images are digital previews.
- [ ] Approve it: `python3 -m pod approve <slug> --sample-ok`

For fabric, use washable markers instead, then wash and dry it. Add `--product <fabric>`, and `--wash-ok` only if it really washed clean.

## After publishing

In the Etsy listing:

- [ ] Say the item was designed by you with AI help, wherever Etsy asks how it was made.
- [ ] Check that Printify's print provider is listed as your production partner.
- [ ] Label the Higgsfield pictures in `docs/mockups/` as mockups. Their coloring is simulated and small details differ from the print.
- [ ] Replace or add to the mockups with your own photos.
- [ ] Set US shipping: Economy free, and Standard about $5 extra, which is the difference in what Printify charges. If both are free, buyers will pick the faster one and you lose the $5. On Etsy, Printify's Economy shows as "Standard Shipping" and its Standard as "Standard Plus".
- [ ] Start with the US only. Economy is US-only, and shipping elsewhere costs more.
- [ ] Read the listing once as a buyer would.

## Before running the ads in `docs/ads/`

- [ ] The sample was checked with colored pencils, since the ads show them in use.
- [ ] The listing is live, and its price matches the $34.99 in the ad.
- [ ] Mark the ad as AI-made wherever the ad platform asks. The people, room and coloring aren't real.
- [ ] Swap in real photos or video of the sample when you have them.
