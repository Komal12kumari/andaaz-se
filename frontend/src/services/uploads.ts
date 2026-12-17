import { api, ApiError } from "./api";

type Presigned = { upload_id: string; url: string; method: "PUT"; headers: Record<string, string> };

const typesByExtension: Record<string, string> = {
  mp4: "video/mp4",
  mov: "video/quicktime",
  webm: "video/webm",
};

/**
 * Sends a video to storage through a presigned URL and resolves with its upload id.
 * XHR rather than fetch, because fetch cannot report upload progress.
 */
export async function uploadVideo(file: File, onProgress: (fraction: number) => void, signal: AbortSignal): Promise<string> {
  // Browsers don't always fill in File.type (notably .mov on Windows), so go by the extension.
  const contentType = typesByExtension[file.name.split(".").pop()?.toLowerCase() ?? ""] ?? file.type;
  const target = await api<Presigned>("/uploads/presign", {
    method: "POST",
    body: { filename: file.name, content_type: contentType, size: file.size },
  });

  await new Promise<void>((resolve, reject) => {
    if (signal.aborted) return reject(signal.reason);
    const xhr = new XMLHttpRequest();
    const abort = () => xhr.abort();
    signal.addEventListener("abort", abort, { once: true });
    const settle = (fn: () => void) => () => {
      signal.removeEventListener("abort", abort);
      fn();
    };

    xhr.open(target.method, target.url);
    for (const [name, value] of Object.entries(target.headers)) xhr.setRequestHeader(name, value);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = settle(() => {
      if (xhr.status >= 200 && xhr.status < 300) return resolve();
      let error: { code?: string; message?: string } | undefined;
      try {
        error = JSON.parse(xhr.responseText).error;
      } catch {
        // Not our envelope; fall through to the generic message.
      }
      reject(new ApiError(error?.message ?? `The upload failed (${xhr.status}).`, xhr.status, error?.code ?? "upload_failed"));
    });
    xhr.onerror = settle(() => reject(new ApiError("The upload was interrupted. Check your connection and try again.", 0, "network_error")));
    xhr.onabort = settle(() => reject(new DOMException("Upload cancelled", "AbortError")));
    xhr.send(file);
  });
  return target.upload_id;
}
