import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

// Load data from the API for a screen: { data, error, loading, reload }
export function useApi(path) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let alive = true;   // ignore answers that arrive after the screen has moved on
    if (!path) return;
    Promise.resolve().then(() => alive ? api(path) : null)
      .then((data) => alive && setState({ path, data, error: null, loading: false }))
      .catch((error) => alive && setState({ path, data: null, error, loading: false }));
    return () => { alive = false; };
  }, [path, tick]);

  const reload = useCallback(() => {
    setState((s) => ({ ...s, loading: true }));
    setTick((t) => t + 1);
  }, []);

  if (state.path !== path) return { data: null, loading: Boolean(path), error: null, reload };
  return { ...state, reload };
}
