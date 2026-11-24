import { useEffect, useState } from "react";
import { devStatus } from "./api";

/** True when the API has the developer trace mounted (FLAG_IT_DEV_TOOLS=1); otherwise /dev/status is a 404. */
export function useDevTools(): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => {
    devStatus().then(
      (status) => setOn(status.dev_tools),
      () => setOn(false),
    );
  }, []);
  return on;
}
