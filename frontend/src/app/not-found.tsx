import { SearchX } from "lucide-react";
import { ComingSoon } from "@/components/coming-soon";

export default function NotFound() {
  return (
    <ComingSoon
      Icon={SearchX}
      title="This page was never written down"
      text="We couldn’t find what you were looking for."
      href="/dashboard"
      action="Open the demo cookbook"
    />
  );
}
