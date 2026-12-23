/* CYO をブラウザ内だけで読む。ファイルは外部へ送らない。 */

const KNOWN = new Set(["YK", "RE", "HO", "KO", "SN", "JD", "MF", "SH", "CZ", "IY", "TO", "CO", "TK", "KI", "ST", "GO"]);
const MIN_FIELDS = { YK: 8, RE: 7, HO: 6, KO: 2, SN: 3, JD: 2, MF: 2, SH: 3, CZ: 9, IY: 3, TO: 3, CO: 2, TK: 2, KI: 3, ST: 6, GO: 4 };
const FORM = { "1": "内服", "2": "内滴", "3": "屯服", "4": "注射", "5": "外用", "6": "浸煎", "7": "湯", "9": "材料" };
const USAGE = {
  "001": "１日３回食前服用", "002": "１日３回食間服用", "003": "１日３回食後服用",
  "004": "１日１回朝服用", "005": "１日１回朝食前服用", "006": "１日１回朝食後服用",
  "007": "１日１回昼服用", "008": "１日１回昼食前服用", "009": "１日１回昼食後服用",
  "010": "１日１回夕服用", "011": "１日１回夕食前服用", "012": "１日１回夕食後服用",
  "013": "１日１回就寝前服用", "014": "授乳時服用", "015": "１日２回朝昼食前服用",
  "016": "１日２回朝昼食後服用", "017": "１日２回朝夕食前服用", "018": "１日２回朝夕食後服用",
  "019": "１日２回昼夕食前服用", "020": "１日２回昼夕食後服用", "021": "１日４回食後寝前服用",
  "022": "毎１時間", "023": "毎２時間", "024": "毎３時間", "025": "毎４時間",
  "026": "毎５時間", "027": "毎６時間", "028": "毎７時間", "029": "毎８時間",
  "030": "毎９時間", "031": "毎１０時間", "032": "毎１１時間", "033": "毎１２時間",
  "034": "毎２４時間", "035": "１日２回朝食前寝前服用", "036": "１日２回朝食後寝前服用",
  "037": "１日２回昼食前寝前服用", "038": "１日２回昼食後寝前服用", "039": "１日２回夕食前寝前服用",
  "040": "１日２回夕食後寝前服用", "041": "１日３回朝昼食前寝前服用", "042": "１日３回朝昼食後寝前服用",
  "043": "１日３回朝夕食前寝前服用", "044": "１日３回朝夕食後寝前服用", "045": "１日３回昼夕食前寝前服用",
  "046": "１日３回昼夕食後寝前服用", "047": "１日４回食前寝前服用", "048": "起床時服用",
  "900": "未コード化用法",
};
const SEX = { "1": "男", "2": "女" };
const HISTORY_NAMES = {
  MN: "レセプト管理", EX: "審査運用", RC: "レコード管理情報", MD: "再審査等申し出",
  RT: "理由対象", JR: "レセプト縦覧", MK: "再審査等申し出結果", HR: "返戻理由",
  JY: "事由", ON: "資格確認運用",
};

function splitCsv(text) {
  const out = [];
  let cur = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"') {
        if (text[i + 1] === '"') { cur += '"'; i++; }
        else quoted = false;
      } else cur += ch;
    } else if (ch === '"' && cur === "") {
      quoted = true;
    } else if (ch === ",") {
      out.push(cur);
      cur = "";
    } else {
      cur += ch;
    }
  }
  out.push(cur);
  return out;
}

function readLines(bytes) {
  let data = bytes;
  let hadEof = false;
  const warnings = [];
  if (data.length && data[data.length - 1] === 0x1a) {
    hadEof = true;
    data = data.subarray(0, data.length - 1);
  } else {
    warnings.push("EOF(0x1A) が末尾にありません");
  }
  const decoder = new TextDecoder("shift_jis", { fatal: true });
  const parts = [];
  let start = 0;
  let crlf = false;
  for (let i = 0; i < data.length - 1; i++) {
    if (data[i] === 13 && data[i + 1] === 10) { crlf = true; break; }
  }
  if (!crlf && data.length) warnings.push("CR+LF ではなく別の改行で分割しました");
  for (let i = 0; i < data.length; i++) {
    if (crlf && data[i] === 13 && data[i + 1] === 10) {
      parts.push(data.subarray(start, i));
      i += 1;
      start = i + 1;
    } else if (!crlf && data[i] === 10) {
      parts.push(data.subarray(start, i));
      start = i + 1;
    }
  }
  if (start < data.length) parts.push(data.subarray(start));
  const lines = [];
  let decodeErrors = 0;
  parts.forEach((part, idx) => {
    let text;
    try {
      text = decoder.decode(part);
    } catch (e) {
      decodeErrors += 1;
      return;
    }
    const fields = splitCsv(text);
    lines.push({ line_no: idx + 1, fields, record_id: (fields[0] || "").trim() });
  });
  return { lines, hadEof, warnings, decodeErrors };
}

function historyInner(fields) {
  if (fields.length < 4) return "";
  const head = (fields[0] || "").trim();
  const inner = (fields[3] || "").trim();
  if (/^\d$/.test(head) && /^[A-Z]{2}$/.test(inner)) return inner;
  return "";
}

function reTail(values) {
  const padded = values.length >= 42 || (
    values.length > 35 &&
    values.slice(15, 34).every((v) => v === "") &&
    (values[35] || "") !== ""
  );
  const at = (i) => (i >= 0 && i < values.length ? values[i] : "");
  if (padded) {
    return {
      dispensingId: at(35),
      kana: at(41),
    };
  }
  return {
    dispensingId: at(15),
    kana: values.length > 15 ? at(values.length - 1) : "",
  };
}

function parseCyo(bytes) {
  const read = readLines(bytes);
  if (!read.lines.length) throw new Error("CYO として読める行がありません");
  if (read.lines[0].record_id !== "YK") throw new Error("先頭が薬局情報レコード（YK）ではありません");

  const doc = {
    pharmacy: null,
    receipts: [],
    bill: null,
    unknown: 0,
    fieldCount: 0,
    decodeErrors: read.decodeErrors,
    hadEof: read.hadEof,
    warnings: read.warnings,
  };
  let current = null;
  let rx = null;
  let disp = null;

  const ensureRx = () => {
    if (!rx) {
      rx = { sh: null, dispensings: [] };
      current.prescriptions.push(rx);
    }
    return rx;
  };
  const ensureDisp = () => {
    if (!disp) {
      disp = { cz: null, medicines: [], equipment: [], comments: [] };
      ensureRx().dispensings.push(disp);
    }
    return disp;
  };

  for (const line of read.lines) {
    const f = line.fields;
    const inner = historyInner(f);
    if (inner) {
      if (current) current.history.push(inner);
      continue;
    }
    const rid = line.record_id;
    if (!KNOWN.has(rid)) {
      doc.unknown += 1;
      if (current) current.unknown += 1;
      continue;
    }
    if (f.length < MIN_FIELDS[rid]) doc.fieldCount += 1;
    const rec = { id: rid, line: line.line_no, f };
    if (rid === "YK") { doc.pharmacy = rec; continue; }
    if (rid === "GO") { doc.bill = rec; continue; }
    if (rid === "RE") {
      current = { re: rec, ko: 0, prescriptions: [], abstracts: [], history: [], unknown: 0 };
      doc.receipts.push(current);
      rx = null;
      disp = null;
      continue;
    }
    if (!current) continue;
    if (rid === "KO") current.ko += 1;
    else if (rid === "SH") {
      rx = { sh: rec, dispensings: [] };
      current.prescriptions.push(rx);
      disp = null;
    } else if (rid === "CZ") {
      disp = { cz: rec, medicines: [], equipment: [], comments: [] };
      ensureRx().dispensings.push(disp);
    } else if (rid === "IY") ensureDisp().medicines.push(rec);
    else if (rid === "TO") ensureDisp().equipment.push(rec);
    else if (rid === "CO") ensureDisp().comments.push(rec);
    else if (rid === "TK") current.abstracts.push(rec);
  }
  return doc;
}

function fmtDate(v) {
  return /^\d{8}$/.test(v || "") ? `${v.slice(0, 4)}-${v.slice(4, 6)}-${v.slice(6)}` : (v || "");
}
function fmtMonth(v) {
  return /^\d{6}$/.test(v || "") ? `${v.slice(0, 4)}-${v.slice(4)}` : (v || "");
}
function at(rec, i) {
  return rec && rec.f[i] != null ? rec.f[i] : "";
}

async function hmacKey(secret) {
  const enc = new TextEncoder();
  return crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
}

async function patientKey(key, material) {
  const sig = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(material));
  return Array.from(new Uint8Array(sig)).map((b) => b.toString(16).padStart(2, "0")).join("");
}

function browserSecret() {
  const name = "cyo_patient_key_secret";
  let secret = localStorage.getItem(name);
  if (!secret) {
    const buf = new Uint8Array(32);
    crypto.getRandomValues(buf);
    secret = Array.from(buf).map((b) => b.toString(16).padStart(2, "0")).join("");
    localStorage.setItem(name, secret);
  }
  return secret;
}

async function buildView(doc, sourceName) {
  const key = await hmacKey(browserSecret());
  const cache = new Map();
  const receipts = [];
  const rows = [];
  const patients = new Set();
  const clinics = new Map();
  const months = new Map();
  let idFromRecord = 0;
  let historyReceipts = 0;

  for (let index = 0; index < doc.receipts.length; index++) {
    const r = doc.receipts[index];
    const re = r.re;
    const tail = reTail(re.f);
    const name = at(re, 4);
    const sex = at(re, 5);
    const birth = at(re, 6);
    const recordId = tail.dispensingId.trim();
    if (recordId) idFromRecord += 1;
    const material = recordId ? `id:${recordId}` : `fallback:${name.trim()}|${birth.trim()}|${sex.trim()}`;
    if (!cache.has(material)) cache.set(material, await patientKey(key, material));
    const pkey = cache.get(material);
    patients.add(pkey);
    const clinic = at(re, 12);
    const clinicCode = at(re, 11);
    const month = at(re, 3);
    const clinicLabel = clinic || clinicCode || "（不明）";
    clinics.set(clinicLabel, (clinics.get(clinicLabel) || 0) + 1);
    months.set(month, (months.get(month) || 0) + 1);
    if (r.history.length) historyReceipts += 1;

    const dispenseDays = new Set();
    let medicineCount = 0;
    const prescriptions = r.prescriptions.map((rx) => {
      const formCode = at(rx.sh, 2);
      const usageCode = at(rx.sh, 3);
      const instruction = at(rx.sh, 4);
      let usage = USAGE[usageCode.padStart(3, "0")] || USAGE[usageCode] || "";
      if (!usageCode) usage = "";
      if (usageCode === "900" && instruction) usage = instruction;
      const form = FORM[formCode] || "";
      const dispensings = rx.dispensings.map((d) => {
        const rxDate = at(d.cz, 2);
        const dispDate = at(d.cz, 3);
        const quantity = at(d.cz, 5);
        if (dispDate) dispenseDays.add(dispDate);
        const medicines = d.medicines.map((m) => ({
          code: at(m, 2), name: "", amount: at(m, 3), once: at(m, 9), line: m.line,
        }));
        for (const m of medicines) {
          medicineCount += 1;
          rows.push({
            receipt: index + 1,
            patient_key: pkey,
            sex,
            birth_month: fmtMonth(birth.replace(/\D/g, "").slice(0, 6)),
            claim_month: fmtMonth(month),
            rx_date: fmtDate(rxDate),
            disp_date: fmtDate(dispDate),
            clinic_code: clinicCode,
            clinic,
            rx_no: at(rx.sh, 1),
            form_code: formCode,
            form,
            usage_code: usageCode,
            usage,
            quantity,
            drug_code: m.code,
            drug: "",
            amount: m.amount,
            public_expense: r.ko > 0,
            line: m.line,
          });
        }
        return {
          rx_date: fmtDate(rxDate),
          disp_date: fmtDate(dispDate),
          quantity,
          medicines,
          equipment: d.equipment.map((e) => ({ code: at(e, 2), amount: at(e, 3), unit: at(e, 4) })),
          comments: d.comments.map((c) => ({ code: at(c, 1), text: at(c, 2) })),
        };
      });
      return {
        no: at(rx.sh, 1),
        form_code: formCode,
        form,
        usage_code: usageCode,
        usage,
        instruction,
        dispensings,
      };
    });

    const hist = new Map();
    for (const h of r.history) hist.set(h, (hist.get(h) || 0) + 1);
    receipts.push({
      index: index + 1,
      receipt_no: at(re, 1),
      patient_key: pkey,
      sex,
      sex_label: SEX[sex] || sex,
      birth_month: fmtMonth(birth.replace(/\D/g, "").slice(0, 6)),
      claim_month: fmtMonth(month),
      clinic_code: clinicCode,
      clinic,
      clinic_address: at(re, 13),
      public_expense: r.ko > 0,
      dispense_days: Array.from(dispenseDays).sort().map(fmtDate),
      medicine_count: medicineCount,
      prescriptions,
      abstracts: r.abstracts.map((a) => ({ code: at(a, 1), text: at(a, 2) })),
      history: Array.from(hist.entries()).sort().map(([id, count]) => ({ id, name: HISTORY_NAMES[id] || "", count })),
      unknown_count: r.unknown,
      line: re.line,
    });
  }

  const yk = doc.pharmacy;
  return {
    source_name: sourceName,
    pharmacy: {
      code: at(yk, 4),
      name: at(yk, 5),
      claim_month: fmtMonth(at(yk, 6)),
    },
    summary: {
      receipts: receipts.length,
      patients: patients.size,
      prescriptions: receipts.reduce((n, r) => n + r.prescriptions.length, 0),
      medicines: rows.length,
      clinics: clinics.size,
      patient_id_from_record: idFromRecord,
      history_receipts: historyReceipts,
      unknown_records: doc.unknown,
      field_count_issues: doc.fieldCount,
      decode_errors: doc.decodeErrors,
      had_eof: doc.hadEof,
      bill_total: at(doc.bill, 1),
      drug_master_loaded: false,
    },
    warnings: doc.warnings,
    clinics: Array.from(clinics.entries()).sort((a, b) => b[1] - a[1]).map(([name, count]) => ({ name, count })),
    months: Array.from(months.entries()).sort().map(([month, count]) => ({ month: fmtMonth(month), count })),
    receipts,
    rows,
  };
}

async function parseCyoBytes(buffer, sourceName) {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
  return buildView(parseCyo(bytes), sourceName);
}
