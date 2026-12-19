import type {
  Locale,
  Status,
  Field,
  Pair,
  Specs,
  Result,
  Family,
} from "./types";

export const request = async <T>(
  path: string,
  body?: unknown,
  method?: string,
  key?: string,
): Promise<T> => {
  const response = await fetch("/api/v1" + path, {
    method: method || (body ? "POST" : "GET"),
    headers: body
      ? {
          "Content-Type": "application/json",
          "Idempotency-Key": key || crypto.randomUUID(),
        }
      : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const json = await response.json();
  if (!response.ok || json.code !== 0)
    throw new Error(json.message || "Request failed");
  return json.data as T;
};

export const encodeFile = async (file: Blob): Promise<string> => {
  if (file.size > 4194304)
    throw new Error("文件上限为 4 MiB / Maximum file size is 4 MiB");
  const buffer = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  for (let i = 0; i < buffer.length; i += 16384)
    binary += String.fromCharCode(...buffer.subarray(i, i + 16384));
  return btoa(binary);
};
export async function preview<T>(file: File, role: "catalog" | "rfq") {
  const content = await encodeFile(file);
  return (
    await request<{ items: T[] }>("/previews", {
      content,
      name: file.name,
      role,
    })
  ).items;
}

export function save(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 6000);
}
export async function download(
  id: string,
  kind: "zip" | "html" | "xlsx",
  locale: Locale,
) {
  const { filename, content } = await request<{
    filename: string;
    content: string;
  }>("/batches/" + id + "/exports/" + kind + "?locale=" + locale);
  const bytes = Uint8Array.from(atob(content), (c) => c.charCodeAt(0));
  save(filename, new Blob([bytes], { type: "application/octet-stream" }));
}
export function template(name: string, rows: string[][]) {
  const csv = rows
    .map((row) =>
      row.map((cell) => '"' + cell.replaceAll('"', '""') + '"').join(","),
    )
    .join("\r\n");
  save(
    name,
    new Blob(["\ufeff" + csv + "\r\n"], { type: "text/csv;charset=utf-8" }),
  );
}
export const statusList: Status[] = [
  "clarify",
  "conflict",
  "match",
  "unlisted",
];
const labels: Record<Status, [string, string]> = {
  match: ["字段一致", "Aligned"],
  conflict: ["规格冲突", "Conflict"],
  clarify: ["待澄清", "Clarify"],
  unlisted: ["未收录", "Unlisted"],
};
export const statusName = (s: Status, t: Pair) => t(...labels[s]);
const names: Record<Field, [string, string]> = {
  family: ["品类", "Type"],
  diameter: ["公称直径", "Diameter"],
  length: ["长度", "Length"],
  grade: ["材质 / 等级", "Grade"],
  pitch: ["螺距", "Pitch"],
  standard: ["标准", "Standard"],
  finish: ["表面处理", "Finish"],
  thread: ["螺纹范围", "Thread"],
};
export const fieldName = (key: Field, t: Pair) => t(...names[key]);
const families: Record<Family, [string, string]> = {
  socket: ["内六角圆柱头螺钉", "Socket cap screw"],
  hex: ["外六角螺栓", "Hex bolt"],
  countersunk: ["内六角沉头螺钉", "Countersunk screw"],
  button: ["内六角圆头螺钉", "Button head screw"],
  nut: ["六角螺母", "Hex nut"],
  washer: ["平垫圈", "Flat washer"],
};
export const familyName = (key: Family | null, t: Pair) =>
  key ? t(...families[key]) : t("其他品类", "Other item");
export function formatField(key: Field, v: string | null, t: Pair) {
  if (!v) return t("未注明", "Unspecified");
  if (key === "family") return familyName(v as Family, t);
  if (key === "length" || key === "pitch") return v + " mm";
  return (
    (
      {
        Zn: t("镀锌", "Zinc plated"),
        full: t("全牙", "Full"),
        partial: t("半牙", "Partial"),
        "black oxide": t("发黑", "Black oxide"),
      } as Record<string, string>
    )[v] || v
  );
}
export function shortSpecs(s: Specs) {
  return [
    [s.diameter, s.pitch, s.length].filter(Boolean).join(" × "),
    s.standard,
    s.grade,
    s.finish,
  ]
    .filter(Boolean)
    .join("  ·  ");
}
export function finding(r: Result, t: Pair) {
  const first = r.candidates[0];
  if (r.status === "unlisted")
    return t(
      "当前目录没有这一品类的可比记录，请核实名称与规格。",
      "No comparable record. Check the item type and specification.",
    );
  if (r.status === "match")
    return t(
      "仅有这条目录记录符合已列字段。可复核原文后确认。",
      "Only this record agrees with all checked fields. Verify the source before accepting.",
    );
  if (r.specs.notes.length)
    return t(
      "部分描述超出识别范围，已保留原文，请向买方核实。",
      "Some wording needs verification. Check the original request with the buyer.",
    );
  if (r.status === "conflict") {
    const check = first?.checks.find((c) => c.state === "different");
    if (check) {
      const a = formatField(check.field, check.requested, t),
        b = formatField(check.field, check.catalog, t),
        label = fieldName(check.field, t);
      return t(
        label + "不符。询价要求 " + a + "，首条候选为 " + b + "。",
        label +
          " differs. The buyer requested " +
          a +
          " and the leading candidate lists " +
          b +
          ".",
      );
    }
  }
  const fields = r.reasons
    .filter((k) => k in names)
    .map((k) => fieldName(k as Field, t));
  if (r.reasons.includes("quantity")) fields.push(t("数量", "quantity"));
  const missing = fields.join(t("、", ", "));
  if (r.viable > 1)
    return t(
      "有 " +
        r.viable +
        " 个候选符合已列要求，请确认" +
        (missing || "具体料号") +
        "。",
      r.viable +
        " candidates agree. Confirm " +
        (missing || "the exact SKU") +
        ".",
    );
  return t(
    "请补充或核实" + (missing || "原文中的其他要求") + "。",
    "Confirm " + (missing || "the remaining requirements") + ".",
  );
}
