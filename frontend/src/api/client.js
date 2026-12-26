import axios from "axios";
export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "",
  withCredentials: true,
  timeout: import.meta.env.PROD ? 90000 : 30000,
});
let accessToken = null,
  refreshPromise = null,
  generation = 0;
export function setAccessToken(token) {
  accessToken = token;
  generation++;
  refreshPromise = null;
}
export function refreshSession() {
  if (!refreshPromise) {
    const current = generation;
    refreshPromise = api
      .post("/api/v1/auth/refresh")
      .then(({ data }) => {
        if (current !== generation) throw new Error("Session changed");
        accessToken = data.access_token;
        return data;
      })
      .catch((error) => {
        if (current === generation) {
          accessToken = null;
          window.dispatchEvent(new Event("session-expired"));
        }
        throw error;
      })
      .finally(() => {
        if (current === generation) refreshPromise = null;
      });
  }
  return refreshPromise;
}
api.interceptors.request.use((config) => {
  config.sessionGeneration = generation;
  if (accessToken) config.headers.Authorization = "Bearer " + accessToken;
  return config;
});
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const request = error.config;
    // A sleeping Render service can return a gateway error while it starts.
    // Only replay public reads. A live search consumes the provider quota.
    if (
      request?.method === "get" &&
      /^\/api\/v1\/(analytics\/|jobs\/library(?:\?|$)|forecasts\/|assistant\/status$)/.test(
        request.url,
      ) &&
      [502, 504].includes(error.response?.status) &&
      (request.wakeRetries || 0) < 2
    ) {
      request.wakeRetries = (request.wakeRetries || 0) + 1;
      await new Promise((resolve) =>
        setTimeout(resolve, 4000 * request.wakeRetries),
      );
      if (request.signal?.aborted || request.sessionGeneration !== generation)
        throw error;
      return api(request);
    }
    if (
      error.response?.status !== 401 ||
      !request ||
      request.retried ||
      request.sessionGeneration !== generation ||
      !request.headers.Authorization ||
      /auth\/(refresh|logout|login|register)$/.test(request.url)
    )
      throw error;
    request.retried = true;
    if (request.headers.Authorization === "Bearer " + accessToken)
      await refreshSession();
    if (request.sessionGeneration !== generation) throw error;
    return api(request);
  },
);
export function message(error) {
  const info = error?.response?.data?.error;
  if (info?.code === "validation_error" && info.details?.length)
    return info.details.map((d) => d.message).join(". ");
  return (
    info?.message ||
    (error?.code === "ECONNABORTED"
      ? "This is taking longer than expected. Please try again."
      : "Cannot reach the service. Check your connection and try again.")
  );
}
