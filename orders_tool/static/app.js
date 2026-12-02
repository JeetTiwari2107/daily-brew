"use strict";

const searchForm = document.getElementById("search-form");
const searchInput = document.getElementById("search-query");
const searchButton = document.getElementById("search-button");
const searchStatus = document.getElementById("search-status");
const searchResults = document.getElementById("search-results");
const demoDate = document.getElementById("demo-date");
const ticketStatus = document.getElementById("ticket-status");
const ticketList = document.getElementById("ticket-list");
const loadMoreButton = document.getElementById("load-more");

let ticketOffset = 0;
let ticketTotal = 0;

async function fetchJson(url) {
  const response = await fetch(url, { headers: { Accept: "application/json" } });
  let payload;
  try {
    payload = await response.json();
  } catch (_error) {
    throw new Error("The server response was not readable.");
  }
  if (!response.ok) {
    throw new Error(payload.error || "The request could not be completed.");
  }
  return payload;
}

function setDemoDate(value) {
  demoDate.textContent = value;
}

function addText(parent, tagName, text, className) {
  const element = document.createElement(tagName);
  element.textContent = text;
  if (className) {
    element.className = className;
  }
  parent.append(element);
  return element;
}

function statusName(value) {
  const names = {
    packed: "Packed",
    shipped: "Shipped",
    delivered: "Delivered",
    returned: "Returned",
  };
  return names[value] || value || "Unknown";
}

function makeBadge(text, kind) {
  const badge = document.createElement("span");
  const safeKinds = ["status", "overdue", "multiple"];
  const chosenKind = safeKinds.includes(kind) ? kind : "status";
  badge.className = `badge badge--${chosenKind}`;
  badge.textContent = text;
  return badge;
}

function showRetry(target, message, retryAction) {
  target.replaceChildren();
  const paragraph = addText(target, "p", message);
  const retryButton = document.createElement("button");
  retryButton.type = "button";
  retryButton.className = "button";
  retryButton.textContent = "Retry";
  retryButton.addEventListener("click", async () => {
    retryButton.disabled = true;
    await retryAction(retryButton);
  });
  target.append(paragraph, retryButton);
}

function renderSearch(data) {
  searchResults.replaceChildren();
  if (!data.customer || data.orders.length === 0) {
    addText(
      searchResults,
      "p",
      "No orders found for that phone, order ID or AWB."
    );
    return;
  }

  const summary = document.createElement("div");
  summary.className = "customer-summary";
  const customer = document.createElement("p");
  customer.textContent = `${data.customer.name} (${data.customer.phone})`;
  summary.append(customer);
  if (data.customer.multiple_open_tickets) {
    summary.append(
      makeBadge(`${data.customer.open_tickets} open tickets`, "multiple")
    );
  }
  searchResults.append(summary);

  const wrapper = document.createElement("div");
  wrapper.className = "table-scroll";
  const table = document.createElement("table");
  const headings = [
    "Order", "Created", "Status", "Courier", "AWB", "Pin code", "Items", "Total", "Flags",
  ];
  const head = document.createElement("thead");
  const headerRow = document.createElement("tr");
  for (const heading of headings) {
    addText(headerRow, "th", heading);
  }
  head.append(headerRow);
  table.append(head);

  const body = document.createElement("tbody");
  for (const order of data.orders) {
    const row = document.createElement("tr");
    const values = [
      order.order_id,
      order.created_at,
      statusName(order.status),
      order.courier || "-",
      order.awb || "-",
      order.pincode,
      order.items,
      String(order.total),
    ];
    for (const value of values) {
      addText(row, "td", value);
    }
    const flagsCell = document.createElement("td");
    flagsCell.className = "badge-row";
    flagsCell.append(makeBadge(statusName(order.status), "status"));
    if (order.overdue) {
      flagsCell.append(
        makeBadge(
          `Overdue: shipped ${order.age_days} days ago, not delivered`,
          "overdue"
        )
      );
    }
    row.append(flagsCell);
    body.append(row);
  }
  table.append(body);
  wrapper.append(table);
  searchResults.append(wrapper);
}

async function performSearch(value, triggerButton, scrollResults = false) {
  const button = triggerButton || searchButton;
  const query = value.trim();
  if (!query) {
    searchStatus.textContent = "Enter a phone number, order ID or AWB.";
    searchResults.replaceChildren();
    addText(searchResults, "p", "Enter a phone number, order ID or AWB.");
    searchInput.focus();
    return;
  }
  button.disabled = true;
  searchStatus.textContent = "Searching orders...";
  try {
    const data = await fetchJson(`/api/search?q=${encodeURIComponent(query)}`);
    setDemoDate(data.today);
    renderSearch(data);
    searchStatus.textContent = "Search complete.";
  } catch (_error) {
    showRetry(searchResults, "We couldn't load these orders. Please try again.", retryButton =>
      performSearch(query, retryButton, scrollResults)
    );
    searchStatus.textContent = "Search failed.";
  } finally {
    button.disabled = false;
    if (scrollResults) {
      searchResults.scrollIntoView();
    }
  }
}

function renderTicket(ticket) {
  const card = document.createElement("article");
  card.className = "ticket-card";
  addText(card, "h3", `Ticket ${ticket.ticket_id}`);

  const meta = document.createElement("div");
  meta.className = "ticket-meta";
  addText(meta, "p", `${ticket.channel} · ${ticket.created_at}`);
  card.append(meta);
  addText(card, "p", ticket.message, "ticket-message");

  if (ticket.order_id) {
    const latest = document.createElement("p");
    latest.textContent = `Latest order: ${ticket.order_id} (${ticket.customer_name})`;
    card.append(latest);
    const badges = document.createElement("div");
    badges.className = "badge-row";
    badges.append(makeBadge(statusName(ticket.order_status), "status"));
    if (ticket.overdue) {
      badges.append(
        makeBadge(
          `Overdue: shipped ${ticket.age_days} days ago, not delivered`,
          "overdue"
        )
      );
    }
    if (ticket.multiple_open_tickets) {
      badges.append(
        makeBadge(`${ticket.open_tickets} open tickets`, "multiple")
      );
    }
    card.append(badges);
    if (ticket.courier || ticket.awb) {
      const shipment = [ticket.courier, ticket.awb ? `AWB ${ticket.awb}` : ""]
        .filter(Boolean)
        .join(" · ");
      addText(card, "p", shipment);
    }
  } else {
    addText(card, "p", "No order is linked to this customer yet.");
  }

  const label = document.createElement("label");
  const textarea = document.createElement("textarea");
  textarea.id = `reply-draft-${ticket.ticket_id}`;
  textarea.value = ticket.reply || "";
  textarea.className = "reply-textarea";
  label.className = "reply-label";
  label.htmlFor = textarea.id;
  label.textContent = "Editable reply draft";
  card.append(label, textarea);

  const actions = document.createElement("div");
  actions.className = "ticket-actions";
  const copyButton = document.createElement("button");
  copyButton.type = "button";
  copyButton.className = "button";
  copyButton.textContent = "Copy reply";
  const viewButton = document.createElement("button");
  viewButton.type = "button";
  viewButton.className = "button secondary-button";
  viewButton.textContent = "View orders";
  const copyStatus = document.createElement("p");
  copyStatus.className = "copy-status";
  copyStatus.setAttribute("aria-live", "polite");

  copyButton.addEventListener("click", async () => {
    copyButton.disabled = true;
    try {
      await navigator.clipboard.writeText(textarea.value);
      copyStatus.textContent = "Reply copied.";
    } catch (_error) {
      copyStatus.textContent = "Copy is unavailable. Select the reply and copy it manually.";
    } finally {
      copyButton.disabled = false;
    }
  });
  viewButton.addEventListener("click", () => {
    searchInput.value = ticket.customer_phone;
    void performSearch(ticket.customer_phone, viewButton, true);
  });
  actions.append(copyButton, viewButton);
  card.append(actions, copyStatus);
  return card;
}

async function loadTickets(offset, append, triggerButton) {
  const button = triggerButton || loadMoreButton;
  button.disabled = true;
  ticketStatus.textContent = "Loading open tickets...";
  try {
    const data = await fetchJson(`/api/tickets?offset=${offset}&limit=20`);
    setDemoDate(data.today);
    ticketTotal = data.total;
    if (!append) {
      ticketList.replaceChildren();
    }
    for (const ticket of data.tickets) {
      ticketList.append(renderTicket(ticket));
    }
    ticketOffset = offset + data.tickets.length;
    loadMoreButton.hidden = ticketOffset >= ticketTotal;
    loadMoreButton.disabled = ticketOffset >= ticketTotal;
    ticketStatus.textContent = `Showing ${ticketOffset} of ${ticketTotal} open tickets.`;
  } catch (_error) {
    showRetry(ticketList, "We couldn't load the ticket list. Please try again.", retryButton =>
      loadTickets(offset, append, retryButton)
    );
    ticketStatus.textContent = "Ticket loading failed.";
  } finally {
    if (button.isConnected) {
      button.disabled = false;
    }
  }
}

searchForm.addEventListener("submit", event => {
  event.preventDefault();
  void performSearch(searchInput.value, searchButton);
});

loadMoreButton.addEventListener("click", () => {
  void loadTickets(ticketOffset, true, loadMoreButton);
});

void loadTickets(0, false, loadMoreButton);
