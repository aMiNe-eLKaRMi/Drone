import { useEffect, useState } from "react";
import { api } from "./api";

/** Authenticated image as an object URL, revoked on change/unmount (no leaked blobs). */
export function useAuthImage(path: string | null) {
  const [state, setState] = useState<{ url: string; error: string }>({ url: "", error: "" });
  useEffect(() => {
    if (!path) return;
    let active = true;
    let url = "";
    setState({ url: "", error: "" });
    api<Blob>(path, { headers: { Accept: "application/octet-stream" } })
      .then((blob) => {
        url = URL.createObjectURL(blob);
        if (active) setState({ url, error: "" });
        else URL.revokeObjectURL(url);
      })
      .catch((e: Error) => active && setState({ url: "", error: e.message }));
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [path]);
  return state;
}
