const invoke = window.__TAURI__?.core.invoke;
export const desktop = !!invoke;
export const customFrame = desktop && navigator.userAgent.includes("Windows");
export const command = async (action, value = null) => {
  if (!desktop) return false;
  return invoke("desktop", { action, value });
};

let session;
export async function api(path, options = {}) {
  if (!desktop) return fetch(path, options);
  session ??= invoke("session");
  const [origin, token] = await session;
  return fetch(origin + path, {
    ...options,
    headers: { ...options.headers, Authorization: "Bearer " + token },
  });
}

export function taskbar(tabs) {
  const active = tabs.filter((t) => t.running);
  const count = active.reduce((sum, t) => sum + t.total, 0);
  if (!count) return null;
  return Math.floor((100 * active.reduce((sum, t) => sum + t.finished, 0)) / count);
}
