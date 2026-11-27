/**
 * Minimal typed HTTP client using browser cookies (`credentials: "include"`).
 *
 * Why this is designed this way:
 * Keeps auth tokens in httpOnly cookies instead of localStorage so XSS cannot
 * read session credentials, while parsing JSON error payloads consistently.
 */

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...options,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (body && typeof body.detail === "string") {
        detail = body.detail;
      }
    } catch {
      // keep default status message
    }
    throw new Error(detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}
