const TOKEN_KEY = "residia.session";
export const getToken = () => sessionStorage.getItem(TOKEN_KEY);
export const setToken = (token: string | null) =>
  token
    ? sessionStorage.setItem(TOKEN_KEY, token)
    : sessionStorage.removeItem(TOKEN_KEY);

/** Error of an API call; ``detail`` keeps structured server details (e.g. a confirmation request). */
export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly detail: unknown = null) {
    super(message);
    this.name = "ApiError";
  }
}

export async function api<T = any>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...options, headers });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError")
      throw error;
    throw new Error(
      "Le serveur est indisponible. Vérifiez votre connexion et réessayez.",
      { cause: error },
    );
  }
  if (!response.ok) {
    if (response.status === 401 && token) {
      setToken(null);
      window.dispatchEvent(new Event("residia-session-expired"));
    }
    const data = await response.json().catch(() => null);
    const detail = data?.detail;
    throw new ApiError(
      typeof detail === "string"
        ? detail
        : typeof detail?.message === "string"
          ? detail.message
          : `La requête a échoué (${response.status}).`,
      response.status,
      detail ?? null,
    );
  }
  if (
    options.headers &&
    new Headers(options.headers).get("Accept") === "application/octet-stream"
  )
    return (await response.blob()) as T;
  return response.status === 204 ? (undefined as T) : response.json();
}

export const post = <T = any>(path: string, data: unknown = {}) =>
  api<T>(path, { method: "POST", body: JSON.stringify(data) });
export const patch = <T = any>(path: string, data: unknown) =>
  api<T>(path, { method: "PATCH", body: JSON.stringify(data) });

export async function download(path: string, filename: string) {
  const blob = await api<Blob>(path, {
    headers: { Accept: "application/octet-stream" },
  });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
