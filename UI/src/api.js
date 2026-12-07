export const BASE =
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.DEV ? "http://localhost:8000" : "");
export async function request(path, params = {}, method = "GET", token = "") {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params))
    if (value !== null && value !== undefined && value !== "")
      query.set(key, String(value));
  const response = await fetch(
    `${BASE}${path}${query.size ? "?" + query : ""}`,
    {
      method,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      signal: AbortSignal.timeout(25000),
      cache: "no-store",
    },
  );
  const data = await response.json();
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail
          .map((e) => `${e.loc?.at(-1) || "Input"}: ${e.msg}`)
          .join("; ")
      : data.detail;
    const error = new Error(
      detail || "Something went wrong. Please try again.",
    );
    error.status = response.status;
    throw error;
  }
  return data;
}
