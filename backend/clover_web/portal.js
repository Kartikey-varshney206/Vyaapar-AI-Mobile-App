import {mobileTools} from "./mobile-tools.js";

const app = document.querySelector("#app");
const tabs = document.querySelector("#tabs");
const logout = document.querySelector("#logout");
const topbar = document.querySelector("#topbar");
let user;
let active = "Home";
let stopHomePrices;
let stopOrderRefresh;

function node(tag, text, attrs = {}) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
  return element;
}

async function api(path, method = "GET", body) {
  const response = await fetch("/api/" + path, {
    method,
    ...(body && {headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check the supplied fields and try again.");
  return data;
}

function button(text, action) {
  const result = node("button", text, {type: "button"});
  result.addEventListener("click", async () => {
    result.disabled = true;
    try { await action(); } catch (error) { report(error); } finally { result.disabled = false; }
  });
  return result;
}

function report(error) {
  app.querySelector(".error")?.remove();
  const formStatus = app.querySelector(".form-status");
  if (formStatus) formStatus.replaceChildren(node("p", error.message, {class: "error", role: "alert"}));
  else app.prepend(node("p", error.message, {class: "error", role: "alert"}));
}

function form(title, fields, label, submit) {
  const result = node("form");
  if (title) result.append(node("h2", title));
  for (const [name, caption, type = "text", value = "", optional = false] of fields) {
    const wrapper = node("label", caption);
    const input = node(type === "textarea" ? "textarea" : "input", null, {name, type});
    input.value = value;
    input.required = !optional;
    if (name === "account") {
      input.autocomplete = "username";
      input.spellcheck = false;
    }
    if (type === "password") input.autocomplete = "current-password";
    wrapper.append(input);
    result.append(wrapper);
  }
  const action = node("button", label, {type: "submit"});
  result.append(action);
  result.addEventListener("submit", async (event) => {
    event.preventDefault();
    action.disabled = true;
    try { await submit(Object.fromEntries(new FormData(result))); }
    catch (error) { report(error); }
    finally { action.disabled = false; }
  });
  return result;
}

function signIn(role = "owner", setup = false, account = "", notice = "") {
  tools.leave();
  stopHomePrices?.();
  stopOrderRefresh?.();
  user = undefined;
  document.body.classList.remove("supplier-session");
  tabs.hidden = logout.hidden = topbar.hidden = true;
  document.body.classList.add("signed-out");
  const hero = node("div", null, {class: "login-hero"});
  hero.append(node("img", null, {src: "/icon-192.png", width: "64", height: "64", alt: ""}),
    node("h1", "Vyapaar AI"), node("p", "Clover Enterprise"));
  const sheet = node("div", null, {class: "login-sheet"});
  const roles = node("div", null, {class: "role-toggle", role: "group", "aria-label": "Account type"});
  for (const [key, label] of [["owner", "SME Owner"], ["supplier", "Supplier"]]) {
    const choice = button(label, () => signIn(key));
    choice.setAttribute("aria-pressed", String(key === role));
    roles.append(choice);
  }
  const status = node("div", null, {class: "form-status", "aria-live": "polite"});
  if (notice) status.append(node("p", notice, {class: "notice"}));
  const credentials = setup
    ? form(null, [["code", "Invitation code"], ["password", "New password", "password"]], "Set password", async (data) => {
        const result = await api("activate", "POST", data);
        signIn("supplier", false, result.account, "Password set. Sign in to finish your supplier profile.");
      })
    : form(null, [["account", role === "owner" ? "Business name" : "Supplier name or ID", "text", account || (role === "owner" ? "Clover Enterprise" : "")],
        ["password", "Password", "password"]], "Sign in", async (data) => {
        await api("login", "POST", {...data, role});
        await start();
      });
  credentials.className = "login-form";
  const password = credentials.elements.password;
  if (setup) {
    password.autocomplete = "new-password";
    password.minLength = 12;
  }
  const togglePassword = button("Show", () => {
    const visible = password.type === "password";
    password.type = visible ? "text" : "password";
    togglePassword.textContent = visible ? "Hide" : "Show";
    togglePassword.setAttribute("aria-label", visible ? "Hide password" : "Show password");
  });
  togglePassword.className = "password-toggle";
  togglePassword.setAttribute("aria-label", "Show password");
  const passwordField = node("div", null, {class: "password-field"});
  password.before(passwordField);
  passwordField.append(password, togglePassword);
  credentials.querySelector('[type="submit"]').before(status);
  sheet.append(roles, node("h2", setup ? "Set your password" : "Sign in"),
    node("p", setup ? "Enter the invitation code from Clover Enterprise and choose a password of at least 12 characters."
      : role === "owner" ? "Open your Clover Enterprise dashboard." : "View your orders and delivery requests.", {class: "login-description"}), credentials);
  if (role === "supplier") {
    const help = button(setup ? "Back to sign in" : "First time here? Set your password", () => signIn("supplier", !setup));
    help.className = "text-action";
    sheet.append(help);
  }
  app.replaceChildren(hero, sheet);
}

const iconPaths = {
  Home: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  Suppliers: "M3 10v11h18V10 M2 10l3-6h14l3 6 M2 10h20 M9 21v-7h6v7",
  Orders: "M4 5h16v16H4z M8 3v4 M16 3v4 M4 10h16 M8 15h3 M14 15h2",
  Profile: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M4 21a8 8 0 0 1 16 0",
  Advisor: "M3 10v4 M7 6v12 M12 3v18 M17 6v12 M21 10v4",
  Calls: "M5 3h4l2 5-3 2a14 14 0 0 0 6 6l2-3 5 2v4a2 2 0 0 1-2 2C10 21 3 14 3 5a2 2 0 0 1 2-2z",
  revenue: "M4 6h16v12H4z M4 9h16 M8 14h3",
  gross_profit: "M3 17l6-6 4 4 7-8 M15 7h5v5",
  pending: "M3 6h17v13H3z M20 11h-6v4h6",
  low_stock: "M4 8l8-4 8 4v9l-8 4-8-4z M4 8l8 4 8-4 M12 12v9",
};

function icon(key) {
  const ns = "http://www.w3.org/2000/svg";
  const result = document.createElementNS(ns, "svg");
  result.setAttribute("viewBox", "0 0 24 24");
  result.setAttribute("aria-hidden", "true");
  result.classList.add("ui-icon");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", iconPaths[key] || iconPaths.Home);
  result.append(path);
  return result;
}

function chart(series) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 600 130");
  svg.setAttribute("aria-label", "Revenue and gross profit over time");
  svg.setAttribute("role", "img");
  const values = series.flatMap((point) => [point.revenue, point.gross_profit]);
  const min = Math.min(0, ...values);
  const range = Math.max(1, Math.max(...values) - min);
  for (const [key, color] of [["revenue", "#174637"], ["gross_profit", "#80a746"]]) {
    const line = document.createElementNS(svg.namespaceURI, "polyline");
    line.setAttribute("points", series.map((p, i) => `${4 + i * 592 / Math.max(series.length - 1, 1)},${126 - (p[key] - min) * 122 / range}`).join(" "));
    line.setAttribute("stroke", color);
    line.setAttribute("stroke-width", "3");
    line.setAttribute("fill", "none");
    svg.append(line);
  }
  return svg;
}

async function home(period = "all") {
  const [dashboard, suppliers, orders] = await Promise.all([api("dashboard?period=" + period), api("suppliers"), api("orders")]);
  if (active !== "Home" || user?.role !== "owner") return;
  stopHomePrices?.();
  stopOrderRefresh?.();
  const metrics = node("div", null, {class: "grid"});
  const metricRoutes = {gross_profit: "Growth", pending: "Collections", low_stock: "Suppliers"};
  for (const item of dashboard.kpis) {
    const route = metricRoutes[item.key];
    const card = route ? button("", () => show(route)) : node("section");
    card.className = "metric-card";
    const badge = node("span", null, {class: "icon-badge " + item.key});
    badge.append(icon(item.key));
    card.append(badge, node("small", {pending: "Pending Dues", low_stock: "Low Stock"}[item.key] || item.label),
      node("strong", item.value >= 1000 ? new Intl.NumberFormat("en-IN", {style: "currency", currency: "INR",
        notation: "compact", maximumFractionDigits: 1}).format(item.value) : item.display, {class: "metric"}),
      node("small", item.sub));
    metrics.append(card);
  }
  const sales = node("section");
  const legend = node("div", null, {class: "chart-legend"});
  legend.append(node("span", "Revenue"), node("span", "Gross profit"));
  sales.append(node("h2", "Sales Analytics"), legend, chart(dashboard.series));
  const details = node("section");
  details.append(node("h2", "Top products"));
  dashboard.top_products.forEach((product) => {
    const row = node("div", null, {class: "product-row"});
    row.append(node("strong", product.name), node("small", new Intl.NumberFormat("en-IN", {style: "currency", currency: "INR",
      notation: "compact", maximumFractionDigits: 1}).format(product.revenue)));
    details.append(row);
  });
  const agents = node("div", null, {class: "agent-strip"});
  const agentRoutes = {price: "Prices", growth: "Growth", supplier: "Suppliers", collection: "Collections", ledger: "Ledger"};
  dashboard.agents.forEach((agent) => {
    const tile = button("", () => show(agentRoutes[agent.key] || "Advisor"));
    tile.className = "agent-tile";
    tile.append(node("strong", agent.name), node("small", agent.tech), node("small", agent.status, {class: "agent-status"}));
    agents.append(tile);
  });
  const additions = node("section");
  additions.append(node("h2", "New suppliers"));
  const newSuppliers = suppliers.filter((supplier) => !supplier.existing);
  additions.append(node("p", newSuppliers.length
    ? `${newSuppliers.length} added · ${newSuppliers.filter((supplier) => supplier.onboarded).length} onboarded`
    : "No new suppliers yet."), button("View suppliers", () => show("Suppliers")));
  const deliveries = node("section");
  const deliverySummary = node("div");
  const showSummary = (current) => {
    const accepted = current.filter((order) => order.state === "Accepted");
    const first = accepted.filter((order) => order.delivery_at && Date.parse(order.delivery_at) > Date.now())
      .sort((a, b) => Date.parse(a.delivery_at) - Date.parse(b.delivery_at))[0];
    deliverySummary.replaceChildren(node("p",
      `${accepted.length} accepted · ${current.filter((order) => order.state === "Awaiting supplier").length} awaiting supplier`));
    if (first) deliverySummary.append(node("p", `Next delivery ${deliveryDate(first.delivery_at)}`));
  };
  showSummary(orders);
  deliveries.append(node("h2", "Orders & deliveries"), deliverySummary);
  deliveries.append(button("View deliveries", () => show("Orders")));
  const filters = node("div", null, {class: "period-filters", role: "group", "aria-label": "Dashboard period"});
  for (const [key, label] of [["all", "All period"], ["weekly", "Last 7 days"], ["daily", "Last day"]]) {
    const filter = button(label, () => home(key));
    filter.setAttribute("aria-pressed", String(key === period));
    filters.append(filter);
  }
  const heading = node("div", null, {class: "dashboard-heading"});
  const title = node("div");
  title.append(node("h1", "Dashboard"), node("p", `Namaste, ${user.name.split(" ")[0]}`, {class: "subtitle"}));
  heading.append(title, button("Ask AI", () => show("Advisor")));
  const shortcut = (label, caption, route) => {
    const link = button("", () => show(route));
    link.className = "dashboard-shortcut";
    link.append(node("strong", label), node("small", caption));
    return link;
  };
  const prices = node("section");
  prices.append(node("h2", "Product prices"), button("Search", () => show("Prices")),
    node("p", "Popular products · refreshes every 2 min", {class: "subtitle"}));
  const offers = node("div", "Checking prices…");
  prices.append(offers);
  app.replaceChildren(heading,
    additions, deliveries,
    shortcut("Khata onboarding", "Scan paper pages or find saved entries", "Khata"),
    shortcut("Excel Files", "Collections · Supplier quotes · Market prices", "Excel"), prices,
    filters, node("p", `${dashboard.period.label} · ${dashboard.period.from} → ${dashboard.period.to}`, {class: "period-label"}),
    metrics, sales, node("h2", "Agents", {class: "section-title"}), agents,
    button("View agents and tools", () => show("Tools")), details);
  stopHomePrices = tools.popularPrices(offers);
  stopOrderRefresh = watchOrders(showSummary);
}

async function directory() {
  const suppliers = await api("suppliers");
  app.replaceChildren(node("h1", "Suppliers"), form("Add supplier", [["name", "Company name"]], "Create supplier", async (data) => {
    await api("suppliers", "POST", data);
    await directory();
  }));
  const search = node("input", null, {type: "search", placeholder: "Search suppliers", "aria-label": "Search suppliers"});
  const listings = node("div");
  app.append(search, listings);
  const cards = [];
  for (const [existing, label] of [[false, "New suppliers"], [true, "Existing suppliers"]]) {
    const group = node("section");
    group.append(node("h2", label));
    for (const supplier of suppliers.filter((item) => item.existing === existing)) {
      const card = node("section");
      card.append(node("h3", supplier.name), node("p", `${supplier.id} · ${supplier.onboarded ? "Onboarded" : "Onboarding pending"}`));
      if (supplier.profile?.contact) card.append(node("p", `${supplier.profile.contact} · ${supplier.profile.email}`));
      if (supplier.existing) card.append(button("Details & calls", () => tools.supplier(supplier.id)));
      if (supplier.onboarded && supplier.profile?.phone) {
        card.append(button("Call about an order", () => {
          if (!card.querySelector("form")) tools.supplierOrderCall(card, supplier);
        }));
      }
      if (!supplier.onboarded) card.append(button("Generate invitation", async () => {
        const invite = await api(`suppliers/${supplier.id}/invite`, "POST");
        card.querySelector("pre")?.remove();
        card.append(node("pre", `Supplier ID: ${supplier.id}\nOne-time code: ${invite.code}\nExpires in 24 hours.`));
      }));
      cards.push({card, query: `${supplier.name} ${supplier.id}`.toLowerCase()});
      group.append(card);
    }
    listings.append(group);
  }
  search.addEventListener("input", () => {
    const query = search.value.trim().toLowerCase();
    for (const entry of cards) entry.card.hidden = !entry.query.includes(query);
  });
}

async function orderList() {
  stopOrderRefresh?.();
  const orders = await api("orders");
  if (active !== "Orders") return;
  app.replaceChildren(node("h1", user.role === "owner" ? "Deliveries" : "Order notifications"));
  if (user.role === "owner") {
    const calls = await api("supplier-calls");
    const select = node("select", null, {"aria-label": "Verified supplier call"});
    select.append(node("option", "No linked call", {value: ""}));
    calls.forEach((call) => select.append(node("option", call.supplier_id + " · " + call.id, {value: call.id})));
    const transcript = node("pre", "");
    const review = form("Review and send order", [
      ["supplier_id", "Supplier ID"], ["items", "Items, quantities, units and quoted prices", "textarea"],
      ["delivery_at", "Delivery date and time (India)", "datetime-local"], ["instructions", "Delivery notes", "textarea", "", true],
    ], "Send to supplier", async (data) => {
      await api("orders", "POST", {...data, delivery_at: data.delivery_at + ":00+05:30", source_call: select.value || null});
      await orderList();
    });
    select.addEventListener("change", () => {
      const call = calls.find((entry) => entry.id === select.value);
      transcript.textContent = call?.transcript || "";
      if (call) {
        review.elements.supplier_id.value = call.supplier_id;
        review.elements.items.value = call.suggested_items;
        review.elements.delivery_at.value = call.suggested_delivery;
      }
    });
    review.prepend(select, transcript);
    app.append(review);
  }
  const list = node("div");
  renderOrders(list, orders);
  app.append(list);
  let previous = JSON.stringify(orders);
  stopOrderRefresh = watchOrders((current) => {
    const latest = JSON.stringify(current);
    if (latest !== previous && !list.querySelector("form")) {
      renderOrders(list, current);
      previous = latest;
    }
  });
}

function deliveryDate(value) {
  return new Intl.DateTimeFormat("en-IN", {dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata"})
    .format(new Date(value)) + " IST";
}

function watchOrders(render) {
  let active = true;
  let timer;
  async function refresh() {
    try {
      const orders = await api("orders");
      if (active) render(orders);
    } catch {
      // Keep the last successfully loaded orders during a temporary disconnect.
    } finally {
      if (active) timer = setTimeout(refresh, 15000);
    }
  }
  timer = setTimeout(refresh, 15000);
  return () => { active = false; clearTimeout(timer); };
}

function renderOrders(container, orders) {
  container.replaceChildren();
  if (!orders.length) container.append(node("section", "No orders yet."));
  for (const order of orders) {
    const card = node("section");
    const eta = order.delivery_at ? deliveryDate(order.delivery_at) : "";
    const status = eta ? `${order.state === "Accepted" ? "Delivery confirmed for" : "Requested delivery"} ${eta}`
      : "Supplier to confirm delivery time";
    card.append(node("h2", order.state), node("p", status), node("pre", order.items));
    if (user.role === "owner") card.append(node("small", order.supplier_id));
    if (order.instructions) card.append(node("p", order.instructions));
    if (user.role === "supplier" && order.state === "Awaiting supplier") {
      const decide = async (decision) => {
        await api(`orders/${order.id}/decision`, "POST", decision);
        await orderList();
      };
      const actions = node("div");
      actions.append(button("Approve order", () => {
        const schedule = form("When can you deliver?", [
          ["delivery_at", "Delivery date and time (India)", "datetime-local"],
        ], "Confirm delivery", ({delivery_at}) => decide({state: "Accepted", delivery_at: delivery_at + ":00+05:30"}));
        schedule.append(button("Cancel", () => { schedule.remove(); actions.hidden = false; }));
        actions.hidden = true;
        card.append(schedule);
        schedule.elements.delivery_at.focus();
      }), button("Decline", () => decide({state: "Declined"})));
      card.append(actions);
    }
    container.append(card);
  }
}

function onboarding() {
  const fields = [["contact", "Contact person"], ["email", "Email", "email"], ["phone", "Phone (include country code)", "tel"],
    ["address", "Business address"], ["categories", "Product categories"], ["delivery_area", "Delivery area"], ["gstin", "GSTIN", "text", "", true]];
  app.replaceChildren(node("h1", "Supplier profile"), form("Onboarding details", fields.map(
    ([key, label, type, value, optional]) => [key, label, type, user.profile?.[key] ?? value, optional],
  ), "Save profile", async (data) => {
    await api("profile", "PUT", data);
    user = await api("me");
    await show("Orders");
  }));
}

const tools = mobileTools({app, api, node, button, form, report, navigate: show});

async function show(tab) {
  tools.leave();
  stopHomePrices?.();
  stopOrderRefresh?.();
  active = tab;
  document.body.classList.toggle("supplier-session", user.role === "supplier");
  tabs.replaceChildren(...(user.role === "owner" ? ["Home", "Suppliers", "Advisor", "Calls", "Profile"].map((key) => [key, key]) :
    [["Orders", "Notifications"], ["Profile", "Profile"]]).map(([key, label]) => {
    const item = button("", () => show(key));
    item.setAttribute("aria-label", label);
    item.append(icon(key), node("span", label));
    if (key === active) item.setAttribute("aria-current", "page");
    return item;
  }));
  if (tab === "Home") await home();
  if (tab === "Suppliers") await directory();
  if (tab === "Orders") await orderList();
  if (tab === "Profile") {
    if (user.role === "supplier") onboarding();
    else app.replaceChildren(node("h1", "My profile"), node("p", user.name), button("Business tools", () => show("Tools")), button("Sign out", () => logout.click()));
  }
  if (user.role === "owner" && Object.hasOwn(tools, tab) && /^[A-Z]/.test(tab)) await tools[tab]();
  app.scrollTop = 0;
  window.scrollTo(0, 0);
}

async function start() {
  try { user = await api("me"); } catch { signIn(); return; }
  document.body.classList.remove("signed-out");
  tabs.hidden = logout.hidden = topbar.hidden = false;
  await show(user.role === "owner" ? "Home" : user.onboarded ? "Orders" : "Profile");
}

logout.addEventListener("click", async () => {
  try { await api("logout", "POST"); signIn(); } catch (error) { report(error); }
});
start().catch(report);
