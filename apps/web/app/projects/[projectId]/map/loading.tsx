import { PageSkeleton } from "@/components/kit/Skeleton";
import { screenEyebrow } from "@/lib/screens";

// The MAP while it is read: the canvas's place held by one block (audit item 9).
export default function Loading() {
  return <PageSkeleton tone="review" eyebrow={screenEyebrow("map")} title="MAP" body="canvas" wide />;
}
