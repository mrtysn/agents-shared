# Readers per shop

Each reader runs in a tab already open on that shop. Each one takes one search page,
fetched with `fetch()`, and returns cards of the form `{name, href, text}` or offers of
the form `{name, href, price, inStock}`. A runner loops over the shortlist with one request
per model, at least 3 seconds apart. It keeps the cheapest in-stock offer whose name
matches the model's regex and none of the accessory words (kılıf, case, yedek, tek kulak,
yenilenmiş, teşhir…), then saves the result to `localStorage`.

Prices in card text: strip installment lines first, then take the lowest `1.234,56 TL` / `₺1.234`
at or above a floor that suits the category (600 TL for earbuds):

```js
const price = t => { const m = [...t.replace(/\d+\s*(?:x|×|ay)\s*[\d.]+(?:,\d+)?\s*(?:TL|₺)/gi, ' ')
  .matchAll(/(\d{1,3}(?:\.\d{3})+|\d{3,6})(?:,\d{1,2})?\s*(?:TL|₺)|₺\s*(\d{1,3}(?:\.\d{3})+|\d{3,6})/g)]
  .map(x => parseInt((x[1] || x[2]).replace(/\./g, ''), 10)).filter(p => p >= 600); return m.length ? Math.min(...m) : null; };
const page = async url => new DOMParser().parseFromString(await (await fetch(url, {credentials: 'include'})).text(), 'text/html');
```

A regex `g` flag keeps `lastIndex` between `test` and `matchAll`; reset it, or build a fresh
regex, before every `matchAll`.

## Pictures

Collect each offer's picture URL in the same pass as its price: `{name, href, price, img}`.

- **Trendyol**: each entry of the search's `"products"` array has `image` and `images` keys;
  the pictures are on `cdn.dsmcdn.com`, which `fetch-anything-agent get` reaches from the box.
- **WooCommerce shops (Kochler)**: the Store API's `images[0].src`. The box fetches the API and
  the images (`fetch-anything-agent get`, 2026-11-28).
- **Hepsiburada, Amazon, others**: the card's or product page's `<img>`, or the page's
  `og:image`. Not yet read; record the field here the first time. Hepsiburada served the box
  its "Güvenlik" captcha page for product pages on 2026-11-28, so read it in Chrome.

## Teknosa

Search HTML holds the cards. Product links match `-p-\d+`. Climb from each link to the first
ancestor whose text holds a price and is under about 2,500 characters. The link's `title` is the name.
Some cards show only the monthly amount of a four-instalment plan, with no `4 x` before it, so the price
helper returns a quarter of the price (2026-12-24). Read the product page for any Teknosa price you report:
its `application/ld+json` holds `price`, `availability` and `seller.name` (`TEKNOSA`, or an outside seller).
The search misses models: `OLED65C6` and `LG OLED65C64LA` returned nothing on 2026-12-26 while
`LG OLED65B65LA` listed both LG sets, so try a second wording before writing "not listed".

## Vatan Bilgisayar

```js
const cards = d => [...d.querySelectorAll('.product-list--list-page')].map(el => ({
  name: (el.querySelector('.product-list__product-name') || el).textContent.replace(/\s+/g, ' '),
  href: new URL(el.querySelector('a[href]').getAttribute('href'), location.origin).href,
  text: el.textContent.replace(/\s+/g, ' ')}));
// page('/arama/' + encodeURIComponent(q) + '/')
```

The search misses models by wording: on 2026-12-27 `samsung s85h` returned nothing while `QE65S85H` and
`samsung oled 65` listed the set. Try the full code and brand plus type before writing "not listed". A page
whose button is `Stoktaki Mağazalar` instead of `Sepete Ekle` sells in stores only: open it, since every store
may be marked `Teşhir ürünü` (a display set), and such a price is not a new-item price.

## MediaMarkt Türkiye

The search HTML carries the result as JSON. Read it, not the cards:

```js
const h = await (await fetch('/tr/search.html?query=' + encodeURIComponent(q))).text();
const i = h.indexOf('window.__PRELOADED_STATE__ = '), j = h.indexOf('</script>', i);
// the state is a JavaScript literal holding `undefined`, which JSON.parse refuses
const ap = JSON.parse(h.slice(i + 29, j).replace(/;\s*$/, '').replace(/:undefined([,}\]])/g, ':null$1')).apolloState;
// price entries are keyed by a JSON string ('CofrPriceFeature:{"id":"Media:tr:1256507",…}'),
// so index them by their own id field
const PF = {};
for (const k of Object.keys(ap)) if (k.startsWith('CofrPriceFeature')) PF[ap[k].id] = ap[k];
for (const k of Object.keys(ap).filter(k => k.startsWith('GraphqlProduct:'))) {
  const p = ap[k], id = p.id;
  const inStock = ap['CofrOnlineStatusFeature:Media:tr:' + id]?.isAvailableAndBuyable;
  const pf = PF['Media:tr:' + id];
  const amount = Math.min(...[pf?.price?.amount, pf?.promoPrice?.amount].filter(Boolean));
  // p.title, location.origin + p.url
}
```

An outside seller is named in the product page's `application/ld+json` (`seller.name`); MediaMarkt's own
listings have none there. Titles with OUTLET are returned, display or opened sets with a one-year outlet
warranty: list them apart from new ones.

## Trendyol

The search HTML embeds the result list as `"products":[…]` inside
`window["__single-search-result__PROPS"]`. Cut out the array by bracket depth and parse it.
Since 2026-12-24 each product has `title.brand`, `title.name`, `title.officialSeller`, `url`,
`appPrice.newPrice` and, when that is missing, `price.sanitizedPrice`. The older `brand`, `name` and
`price.current` are gone, so a reader using them matches nothing. Strip the query string from `url`
before returning it: Chrome's script tool blocks output that holds query strings. The search lists
only items in stock.

## D&R

Product links match `urunno=`. Search cards fill in their prices after load, so the fetched HTML
lacks them. Read the live search page, or the product page, for the price. The `kablosuz kulaklık`
search page's brand filter shows which audio brands it stocks.

## Amazon Türkiye

Cards are `[data-component-type="s-search-result"]`: the title is in `h2`, the price in
`.a-price .a-offscreen` and the ASIN in `data-asin`. A card with no price ("Normalden yüksek
fiyat") has its offers at `/dp/<ASIN>?aod=1`, in `#aod-offer`. A generic query ("tv stick")
returns remote controls, books and retro-game sticks among the real products: search the model
name, and drop titles with kumanda, kablo, kılıf, uyumlu, Guide.

## Hepsiburada

Search HTML is about 2.5 MB. Product links match `-pm-`; read each card with the `price` and
`page` helpers above, climbing from the link to the first ancestor that holds a price. The
cards after the real results are unrelated recommended products (phones): drop any card whose
name misses the query's brand or model. A card href is sometimes absolute, so test for `http`
before prefixing `https://www.hepsiburada.com`. Marketplace resellers fill a generic query
(unbranded "Mx Box S" boxes, remote controls), so search the model name and keep the brand's
own listings.

## n11

Product links match `/urun/`; titles start with "ÜCRETSİZ KARGO". Card text carries a list
price and a basket price (`SÜPER 15.784 TL SEPETTE 13.416,40 TL`), and the climb to the first
ancestor with a price can land on a container shared by two cards, giving both the same price.
Take a price from the card only when the card's own text holds it; read the product page for one
that matters, and mark a card with no price "no price on card".

## Trendyol

The cut-out `"products"` array is the whole result list. A product URL carries `boutiqueId` and
`merchantId`; the merchant sets the price, so a Xiaomi-branded listing may be a reseller's (its
title says "Xiaomi Türkiye garantili" when the warranty is the importer's). Drop satellite
receivers and Android boxes by name.

## Xiaomi's own store (mi.com/tr)

Open it in Chrome; WebFetch gets 403. Product pages are `/tr/product/<slug>/` (for example
`xiaomi-tv-stick-4k-2nd-gen`) and answer 200, but the prices load in the browser, so they are
not in the fetched HTML. Its search is built in the browser too, and a `product-list` URL
redirects to another domain. Take a store price from a screenshot the owner gives, and link the
product page.

## Reading saved results

`localStorage` belongs to the origin, not the tab: a result saved from a `fetch` loop is read
back from any tab on that shop, so navigate one tab to the shop's home page before reading it.
Close the tabs you opened when the survey is done.

## Trips not yet fixed (pointers, 2026-12-24)

- **`fetch-anything-agent shops` fails on a machine without the fetch-anything checkout**, and the skill
  names no other source for the shop list. Belongs in `SKILL.md`, *The shops*.
- **Repeat listings fill Hepsiburada results.** One product appeared under about 30 product codes, and 13 of
  14 product pages read were that product. The runner does not group by model. Belongs in *Hepsiburada* above.
