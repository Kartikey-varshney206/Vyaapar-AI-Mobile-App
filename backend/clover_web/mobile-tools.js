import {advisorVoice} from "./advisor-voice.js";

const money = new Intl.NumberFormat("en-IN", {style: "currency", currency: "INR"});
const rupees = (amount) => money.format(Number(amount || 0));
const id = encodeURIComponent;

function externalLink(node, destination, label) {
  try {
    const url = new URL(destination);
    if (url.protocol === "https:" || url.protocol === "http:") {
      return node("a", label, {href: url.href, target: "_blank", rel: "noopener noreferrer"});
    }
  } catch {}
  return node("span", label);
}

export function mobileTools({app, api, node, button, form, report, navigate}) {
  let cleanup;
  function leave() { cleanup?.(); cleanup = undefined; }

  function screen(title, back = "Tools") {
    const panel = node("div", null, {class: "tool-panel"});
    app.replaceChildren(node("h1", title), button("Back", () => navigate(back)), panel);
    return panel;
  }

  function card(title, ...body) {
    const result = node("section");
    result.append(node("h2", title), ...body);
    return result;
  }

  function facts(data, keys) {
    const result = node("dl", null, {class: "tool-facts"});
    for (const [key, label] of keys) {
      const value = data[key];
      if (value != null && value !== "") result.append(node("dt", label), node("dd", String(value)));
    }
    return result;
  }

  function selectField(label, name, options) {
    const input = node("select", null, {name});
    input.append(...options.map(([value, text]) => node("option", text, {value})));
    const wrapper = node("label", label);
    wrapper.append(input);
    return wrapper;
  }

  function tools() {
    const panel = node("div", null, {class: "tool-grid"});
    app.replaceChildren(node("h1", "Business tools"), panel);
    for (const [route, title, caption] of [
      ["Advisor", "AI Advisor", "Chat and live ElevenLabs voice"],
      ["Calls", "Calls", "Call activity and transcripts"],
      ["Collections", "Collections", "Pending invoices and collection calls"],
      ["Prices", "Product prices", "Live offers and saved research"],
      ["Growth", "Growth simulator", "Model price changes and profit"],
      ["Ledger", "Ledger", "Entries, statements and ledger calls"],
      ["Approvals", "Approvals", "Review agent actions"],
      ["Excel", "Excel files", "Download market, supplier and collection reports"],
      ["Khata", "Khata onboarding", "Scan paper pages and find saved entries"],
    ]) {
      panel.append(card(title, node("p", caption), button(`Open ${title}`, () => navigate(route))));
    }
  }

  function callCard(call) {
    const details = node("details");
    details.append(node("summary", "Transcript"),
      node("pre", call.transcript_text || "The provider has not returned a transcript yet."));
    const info = card(call.target?.label || call.purpose, facts(call, [
      ["status", "Status"], ["phone", "Called number"], ["created_at", "Started"], ["error", "Provider message"],
      ["poll_error", "Status check"],
    ]), details);
    info.append(button("Refresh status", async () => {
      const updated = await api(`calls/${id(call.id)}`);
      details.open = true;
      const next = callCard(updated);
      next.querySelector("details").open = true;
      info.replaceWith(next);
    }));
    return info;
  }

  async function calls() {
    const panel = screen("Calls");
    const records = await api("calls");
    if (!records.length) panel.append(card("No calls yet"));
    else panel.append(...records.map(callCard));
  }

  function callPanel(container, purpose, targetId, supplier) {
    const result = node("div");
    const fields = supplier ? [["order_details", "Proposed items and quantities", "textarea"]]
      : [["phone", "Recipient phone (E.164)", "tel"]];
    const callForm = form("Place a call", fields, "Review call", async ({phone, order_details}) => {
      const recipient = supplier ? supplier.profile.phone : phone.trim();
      const payload = supplier ? {supplier_id: supplier.id, order_details, recipient_phone: recipient}
        : {purpose, target_id: targetId, phone: recipient, owner_name: "Clover Enterprise", business_name: "Clover Enterprise"};
      const endpoint = supplier ? "supplier-order-call" : "calls";
      const preview = await api(supplier ? endpoint : "calls/preview", "POST", {...payload, confirm: false});
      const confirmation = card(preview.agent, node("p", preview.warning),
        facts(preview.user_data, Object.keys(preview.user_data).map((key) => [key, key.replaceAll("_", " ")])));
      if (preview.blocked_reason) confirmation.append(node("p", preview.blocked_reason));
      for (const reason of preview.config_blockers || []) confirmation.append(node("p", reason));
      if (preview.can_call) confirmation.append(node("p", `Call recipient ${recipient}`),
        button("Confirm and place call", async () => {
          let record;
          try {
            record = await api(endpoint, "POST", {...payload, confirm: true});
          } catch (error) {
            result.replaceChildren();
            throw error;
          }
          result.replaceChildren(callCard(record));
        }));
      confirmation.append(button(supplier ? "Edit proposed order" : "Edit recipient", () => result.replaceChildren()));
      result.replaceChildren(confirmation);
    });
    if (callForm.elements.phone) callForm.elements.phone.placeholder = "+91…";
    callForm.addEventListener("input", () => result.replaceChildren());
    container.append(callForm, result);
  }

  async function collections() {
    const panel = screen("Collections");
    const results = node("div");
    const find = async ({query = "", filter = "overdue"}) => {
      const data = await api(`collections?filter=${id(filter)}&q=${id(query)}`);
      results.replaceChildren(card(`${data.count} invoices · ${data.total_display}`));
      for (const row of data.items) {
        results.append(card(row.shop_name || row.customer_name, facts(row, [
          ["invoice_id", "Invoice"], ["customer_name", "Contact"], ["due_date", "Due"], ["days_overdue", "Days overdue"], ["risk_tier", "Risk"],
        ]), node("strong", rupees(row.amount)), button("View invoice", () => collection(row.invoice_id))));
      }
    };
    const filters = form(null, [["query", "Search customers or invoices", "search", "", true]], "Search", find);
    filters.prepend(selectField("Invoice filter", "filter", [["overdue", "Overdue"], ["all", "All"], ["high", "High risk"]]));
    panel.append(filters, results);
    await find({});
  }

  async function collection(invoiceId) {
    const panel = screen("Collection invoice", "Collections");
    const row = await api(`collections/${id(invoiceId)}`);
    panel.append(card(row.shop_name || row.customer_name, facts(row, [
      ["invoice_id", "Invoice"], ["customer_name", "Contact"], ["invoice_date", "Issued"],
      ["due_date", "Due"], ["as_of", "Snapshot date"], ["risk_tier", "Risk"],
    ]), node("strong", rupees(row.amount))));
    callPanel(panel, "COLLECTION", invoiceId);
    for (const [key, label] of [["payments", "Payments"], ["promises", "Promises"], ["interactions", "Prior conversations"], ["outcomes", "Call outcomes"]]) {
      if (row[key]?.length) panel.append(recordsSection(label, row[key]));
    }
    if (row.calls?.length) panel.append(...row.calls.map(callCard));
  }

  function recordsSection(title, records) {
    const result = card(title);
    for (const record of records) {
      const keys = Object.keys(record).filter((key) => !["secret", "token"].some((word) => key.toLowerCase().includes(word))
        && ["number", "boolean", "string"].includes(typeof record[key]));
      const entry = node("div", null, {class: "record-entry"});
      entry.append(facts(record, keys.map((key) => [key, key.replaceAll("_", " ")])));
      result.append(entry);
    }
    return result;
  }

  async function supplier(supplierId) {
    const panel = screen("Supplier details", "Suppliers");
    const data = await api(`suppliers/${id(supplierId)}`);
    panel.append(card(data.name, facts(data, [["contact_person", "Contact"], ["category", "Category"],
      ["reliability", "Reliability"], ["po_count", "Purchase orders"], ["last_po", "Most recent order"]])));
    for (const po of data.purchase_orders || []) {
      const row = card(po.ProductName || po.PO_ID, facts(po, [["PO_ID", "Order"], ["PODate", "Date"], ["QuantityOrdered", "Quantity"]]),
        button("Call about this order", () => {
          if (!row.querySelector("form")) callPanel(row, "SUPPLIER", po.PO_ID);
        }));
      panel.append(row);
    }
    if (data.low_stock?.length) panel.append(recordsSection("Low stock", data.low_stock));
    if (data.interactions?.length) panel.append(recordsSection("Supplier interactions", data.interactions));
    if (data.calls?.length) panel.append(...data.calls.map(callCard));
  }

  function priceCards(products) {
    return products.map((product) => {
      const result = card(product.product, node("p", product.error || product.note || product.status || ""));
      for (const offer of product.offers || []) {
        result.append(node("p", `${rupees(offer.price)} · ${offer.source || "Listing"} `),
          externalLink(node, offer.url, "Open listing"));
      }
      return result;
    });
  }

  function popularPrices(container) {
    let active = true;
    let timer;
    async function refresh() {
      try {
        const data = await api("product-prices/check", "POST", {query: ""});
        if (!active) return;
        const rows = data.products.map((product) => {
          const row = node("div", null, {class: "product-row"});
          const offers = product.offers || [];
          const price = offers.length ? `From ${rupees(Math.min(...offers.map((offer) => offer.price)))}`
            : product.status === "FAILED" ? "Check failed" : "No sourced price";
          row.append(node("strong", product.product), node("small", price));
          return row;
        });
        container.replaceChildren(...rows);
      } catch (error) {
        if (active) container.textContent = error.message;
      } finally {
        if (active) timer = setTimeout(refresh, 120000);
      }
    }
    refresh();
    return () => { active = false; clearTimeout(timer); };
  }

  async function prices() {
    const panel = screen("Product prices");
    const result = node("div");
    let query = "";
    let requestNumber = 0;
    let active = true;
    let refreshTimer;
    cleanup = () => { active = false; clearTimeout(refreshTimer); };
    async function refresh() {
      const current = ++requestNumber;
      clearTimeout(refreshTimer);
      try {
        const data = await api("product-prices/check", "POST", {query});
        if (active && current === requestNumber) result.replaceChildren(...priceCards(data.products));
      } catch (error) {
        if (active && current === requestNumber) result.replaceChildren(node("p", error.message, {class: "error"}));
      } finally {
        if (active && current === requestNumber) refreshTimer = setTimeout(refresh, 120000);
      }
    }
    panel.append(form(null, [["query", "Product name or pack size", "search", "", true]], "Compare prices", async (data) => {
      query = data.query.trim();
      await refresh();
    }), result);
    const history = node("div");
    panel.append(button("Saved Price Advisor research", async () => {
      const saved = await api("price-advisor/history");
      history.replaceChildren(...(saved.length ? priceCards(saved) : [node("p", "No saved research.")]));
    }), form(null, [["query", "Product for Price Advisor research", "search"]], "Research and save", async (data) => {
      history.replaceChildren(...priceCards([await api("price-advisor/research", "POST", data)]));
    }), history);
    await refresh();
  }

  async function growth() {
    const panel = screen("Growth simulator");
    const baseline = await api("growth/baseline");
    const output = node("div");
    const controls = form(null, [["price", "Price change (%)", "number", "5"]], "Run simulation", async (options) => {
      const value = Number(options.price);
      if (!Number.isFinite(value) || value < -100 || value > 100) throw new Error("Enter a price change between −100 and 100 percent.");
      const result = await api("growth/simulate", "POST", {price_change_pct: value, category_id: options.category || null});
      const reportCard = card("Estimated results", node("p", `Revenue ${rupees(result.baseline.revenue)} → ${rupees(result.simulated.revenue)}`),
        node("p", `Gross profit ${rupees(result.baseline.gross_profit)} → ${rupees(result.simulated.gross_profit)}`),
        ...result.assumptions.map((line) => node("p", line)));
      output.replaceChildren(reportCard);
    });
    controls.elements.price.step = "any";
    controls.prepend(selectField("Category", "category", [["", "All categories"], ...baseline.categories.map((category) => [category.id, category.name])]));
    panel.append(controls, output);
  }

  async function ledger() {
    const panel = screen("Ledger");
    const data = await api("ledger");
    panel.append(card("Summary", node("p", `Sales ${rupees(data.summary.sales_invoiced)} · Net ${rupees(data.summary.net)}`),
      node("p", `Purchases ${rupees(data.summary.purchases)} · Expenses ${rupees(data.summary.expenses)}`)));
    panel.append(form(null, [["text", "New receivable statement", "textarea"]], "Save draft", async (body) => {
      const result = await api("ledger/voice-entry", "POST", {...body, source: "MANUAL_STATEMENT", source_id: crypto.randomUUID()});
      if (result.entry) await ledger();
      else throw new Error("Enter a clear statement that names the customer and the amount they owe.");
    }));
    for (const draft of data.new_entries) {
      panel.append(card(draft.party, node("p", `${rupees(draft.amount)} · Needs review`),
        button("Dismiss draft", async () => {
          await api(`ledger/entries/${id(draft.id)}/dismiss`, "POST");
          await ledger();
        })));
    }
    callPanel(panel, "LEDGER", "ledger");
    panel.append(recordsSection("Recent entries", data.entries));
  }

  async function approvals() {
    const panel = screen("Approvals");
    const rows = await api("approvals");
    if (!rows.length) panel.append(card("No approvals"));
    for (const row of rows) {
      const result = card(row.ActionType || row.ActionID,
        facts(row, [["Status", "Status"], ["EntityName", "For"], ["Reason", "Reason"], ["ProposedDate", "Proposed"]]));
      if (row.Status === "Pending Approval") {
        for (const decision of ["approve", "reject"]) {
          result.append(button(decision === "approve" ? "Approve" : "Reject", async () => {
            await api(`approvals/${id(row.ActionID)}`, "POST", {decision, by: "Clover Enterprise"});
            await approvals();
          }));
        }
      }
      panel.append(result);
    }
  }

  async function excel() {
    const panel = screen("Excel files");
    const state = await api("excel/status");
    const reports = Object.entries(state.files || {});
    if (!reports.length) panel.append(card("No reports available"));
    for (const [key, file] of reports) {
      if (!file) continue;
      panel.append(card(file.filename || file.name || key,
        node("a", "Download Excel file", {href: `/api/excel/files/${id(file.key || key)}`, download: ""})));
    }
  }

  async function photoForOcr(file) {
    const image = node("img");
    const url = URL.createObjectURL(file);
    try {
      await new Promise((resolve, reject) => {
        image.onload = resolve;
        image.onerror = () => reject(new Error("This photo could not be opened. Choose a JPEG or PNG copy."));
        image.src = url;
      });
      const scale = Math.min(1, 2400 / Math.max(image.naturalWidth, image.naturalHeight));
      const canvas = node("canvas", null, {width: Math.max(1, Math.round(image.naturalWidth * scale)),
        height: Math.max(1, Math.round(image.naturalHeight * scale))});
      const drawing = canvas.getContext("2d");
      drawing.fillStyle = "white";
      drawing.fillRect(0, 0, canvas.width, canvas.height);
      drawing.drawImage(image, 0, 0, canvas.width, canvas.height);
      return await new Promise((resolve, reject) => canvas.toBlob((blob) => blob ? resolve(blob) :
        reject(new Error("This photo could not be converted.")), "image/jpeg", .9));
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  function khata() {
    const panel = screen("Khata onboarding");
    const fields = node("div");
    const pageText = node("textarea", null, {rows: "5", maxlength: "16000", "aria-label": "Khata page text"});
    const draft = card("Review Khata page", pageText, fields);
    const entries = [];
    let pageId = crypto.randomUUID();
    const entryKinds = [["party", "Customer or party"], ["entry_date", "Date"], ["details", "Description"], ["amount", "Amount"], ["direction", "Type (Debit, Credit, Due or Paid)"]];
    function addEntry(values = {}) {
      if (entries.length >= 100) throw new Error("Save this page before adding more than 100 rows.");
      const row = node("fieldset");
      row.append(node("legend", "Entry"));
      const entry = {};
      for (const [key, title] of entryKinds) {
        const field = node("label", title);
        const input = node("input");
        entry[key] = input;
        input.value = values[key] || "";
        field.append(input);
        row.append(field);
      }
      entries.push(entry);
      row.append(button("Remove row", () => { entries.splice(entries.indexOf(entry), 1); row.remove(); }));
      fields.append(row);
    }
    const fillEntries = (suggestions) => {
      entries.length = 0;
      fields.replaceChildren();
      suggestions.forEach(addEntry);
    };
    const photo = node("input", null, {type: "file", accept: "image/*", "aria-label": "Choose or take a Khata photo"});
    const language = selectField("OCR languages", "language", [["eng", "English"], ["hin", "Hindi"], ["eng+hin", "English and Hindi"]]);
    const scan = button("Read photo", async () => {
      const file = photo.files[0];
      if (!file) throw new Error("Choose or take a Khata photo first.");
      const image = await photoForOcr(file);
      const response = await fetch(`/api/khata/scan?language=${id(language.querySelector("select").value)}`,
        {method: "POST", headers: {"Content-Type": image.type}, body: image});
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "The scan failed.");
      pageText.value = data.text;
      fillEntries(data.entries);
    });
    panel.append(card("Scan a paper page", photo, language, scan), draft);
    const saveState = node("p", "", {role: "status"});
    draft.append(button("Extract rows from text", async () => fillEntries(await api("khata/suggest", "POST", {text: pageText.value}))),
      button("Add entry", () => addEntry()), button("Save reviewed page", async () => {
        await api("khata/pages", "POST", {page_id: pageId, text: pageText.value,
          entries: entries.map((entry) => Object.fromEntries(Object.entries(entry).map(([key, input]) => [key, input.value])))});
        pageId = crypto.randomUUID();
        pageText.value = "";
        fillEntries([]);
        saveState.textContent = "Khata page saved.";
      }), saveState);
    const matches = node("div");
    panel.append(form("Find entries", [["query", "Customer, date or note", "search", "", true]], "Search saved Khata", async ({query}) => {
      const data = await api(`khata/search?q=${id(query)}`);
      matches.replaceChildren(...(data.entries.length ? data.entries.map((entry) => card(entry.party || "Khata entry",
        facts(entry, entryKinds))) : [node("p", "No matching entries.")]));
      for (const page of data.pages || []) matches.append(card("Matching page text", node("pre", page.text)));
    }), matches);
  }

  function advisor() {
    const panel = screen("AI Advisor");
    const messages = node("div", null, {class: "advisor-messages", "aria-live": "polite"});
    const status = node("p", "Voice is off.", {role: "status"});
    const transcript = (speaker, message) => {
      if (message) messages.append(card(speaker, node("p", message)));
    };
    const voice = advisorVoice(api, (message, active) => {
      status.textContent = message;
      end.hidden = !active;
      start.hidden = active;
    }, transcript);
    const start = button("Start ElevenLabs voice", voice.start);
    const end = button("End voice session", () => voice.stop());
    end.hidden = true;
    const closeVoice = () => voice.stop();
    window.addEventListener("pagehide", closeVoice);
    cleanup = () => { window.removeEventListener("pagehide", closeVoice); closeVoice(); };
    panel.append(card("Voice conversation", status, start, end),
      form(null, [["message", "Ask about your business", "textarea"]], "Send", async ({message}) => {
        transcript("You", message);
        const answer = await api("advisor/chat", "POST", {message, owner_name: "Clover Enterprise", message_id: crypto.randomUUID()});
        transcript("Advisor", answer.text);
        const input = panel.querySelector("[name=message]");
        if (input) input.value = "";
      }), messages);
  }

  return {leave, supplier, popularPrices, supplierOrderCall: (container, supplier) => callPanel(container, "SUPPLIER", supplier.id, supplier),
    Tools: tools, Calls: calls, Advisor: advisor, Collections: collections,
    Prices: prices, Growth: growth, Ledger: ledger, Approvals: approvals, Excel: excel, Khata: khata};
}
