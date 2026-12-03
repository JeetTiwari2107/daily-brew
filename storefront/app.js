"use strict";

const productSelect = document.getElementById("product-select");
const productStatus = document.getElementById("product-status");
const offerBanner = document.getElementById("offer-banner");
const offerStatus = document.getElementById("offer-status");
const demoDateLabel = document.getElementById("demo-date");

async function readJson(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    throw new Error("A local data file could not be loaded.");
  }
  return response.json();
}

function setText(id, value) {
  document.getElementById(id).textContent = String(value);
}

function addListItems(list, values) {
  list.replaceChildren();
  for (const value of values) {
    const item = document.createElement("li");
    item.textContent = value;
    list.append(item);
  }
}

function renderFaqs(faqs) {
  const container = document.getElementById("product-faqs");
  container.replaceChildren();
  for (const item of faqs) {
    const details = document.createElement("details");
    const question = document.createElement("summary");
    const answer = document.createElement("p");
    question.textContent = item.question;
    answer.textContent = item.answer;
    details.append(question, answer);
    container.append(details);
  }
}

function renderReviews(reviews) {
  const container = document.getElementById("product-reviews");
  container.replaceChildren();
  for (const review of reviews) {
    const card = document.createElement("blockquote");
    const quote = document.createElement("p");
    const author = document.createElement("footer");
    quote.textContent = `“${review.text}”`;
    author.textContent = review.author;
    card.className = "review-card";
    card.append(quote, author);
    container.append(card);
  }
}

function formatRupees(value) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(value);
}

async function showProduct(productFile, expectedId) {
  if (!/^[a-z0-9-]+\.json$/.test(productFile)) {
    throw new Error("The product list contains an invalid data file name.");
  }
  const product = await readJson(`data/products/${productFile}`);
  if (product.id !== expectedId || !Array.isArray(product.benefits)
      || !Array.isArray(product.faqs) || !Array.isArray(product.reviews)) {
    throw new Error("The product data is incomplete.");
  }

  setText("product-title", product.name);
  setText("product-subtitle", product.subtitle);
  setText("product-eyebrow", product.eyebrow || "Cold brew, ready to pour.");
  setText("ingredients-kicker", product.ingredients_kicker || "In the bottle");
  setText("product-size", product.size);
  setText("product-price", formatRupees(product.price_inr));
  const mrp = document.getElementById("product-mrp");
  mrp.textContent = product.mrp_inr == null ? "" : "MRP " + formatRupees(product.mrp_inr);
  mrp.hidden = product.mrp_inr == null;
  const art = document.querySelector(".product-art");
  const isBag = product.art === "coffee-bag";
  art.classList.toggle("product-art--beans", isBag);
  document.getElementById("bottle-visual").hidden = isBag;
  document.getElementById("bean-bag-visual").hidden = !isBag;
  setText("art-caption", product.art_caption || "Brewed cold. Served your way.");
  setText("product-ingredients", product.ingredients);
  setText("product-serving", product.serving);
  addListItems(document.getElementById("product-benefits"), product.benefits);
  renderFaqs(product.faqs);
  renderReviews(product.reviews);

  const note = document.getElementById("product-demo-note");
  note.textContent = product.demo_note || "";
  note.hidden = !product.demo_note;
  productStatus.textContent = `${product.name} loaded.`;
}

function dateInIndia() {
  const parts = new Intl.DateTimeFormat("en", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const date = Object.fromEntries(parts.map(part => [part.type, part.value]));
  return `${date.year}-${date.month}-${date.day}`;
}

function selectedDemoDate() {
  const requested = new URLSearchParams(window.location.search).get("today");
  if (requested && /^\d{4}-\d{2}-\d{2}$/.test(requested)
      && !Number.isNaN(Date.parse(`${requested}T00:00:00Z`))
      && new Date(`${requested}T00:00:00Z`).toISOString().slice(0, 10) === requested) {
    demoDateLabel.textContent = `Demo date: ${requested}`;
    demoDateLabel.hidden = false;
    return requested;
  }
  demoDateLabel.hidden = true;
  return dateInIndia();
}

function showOffer(offer) {
  const today = selectedDemoDate();
  if (!window.isBannerActive(offer, today)) {
    offerBanner.hidden = true;
    return;
  }
  setText("offer-title", offer.title);
  setText("offer-message", offer.message);
  setText("offer-code", offer.code);
  setText("offer-dates", `Demo offer dates: ${offer.start_date} to ${offer.end_date}`);
  offerBanner.hidden = false;
  offerStatus.textContent = "";
}

async function startPage() {
  try {
    const catalog = await readJson("data/products.json");
    if (!Array.isArray(catalog.products) || catalog.products.length === 0) {
      throw new Error("No products are listed.");
    }
    productSelect.replaceChildren();
    for (const product of catalog.products) {
      const option = document.createElement("option");
      option.value = product.id;
      option.textContent = product.name;
      productSelect.append(option);
    }
    productSelect.disabled = false;

    const requestedId = new URLSearchParams(window.location.search).get("product");
    const selected = catalog.products.find(item => item.id === requestedId)
      || catalog.products[0];
    productSelect.value = selected.id;
    await showProduct(selected.file, selected.id);
    productSelect.addEventListener("change", async () => {
      const product = catalog.products.find(item => item.id === productSelect.value);
      if (!product) return;
      productStatus.textContent = "Loading product...";
      try {
        await showProduct(product.file, product.id);
      } catch (_error) {
        productStatus.textContent = "Product details could not be loaded.";
      }
    });
  } catch (_error) {
    productStatus.textContent = "Product details could not be loaded.";
  }

  try {
    showOffer(await readJson("data/offer.json"));
  } catch (_error) {
    offerBanner.hidden = true;
    offerStatus.textContent = "Offer details could not be loaded.";
  }
}

void startPage();
