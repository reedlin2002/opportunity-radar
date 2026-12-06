import { Compass } from "lucide-react";
import { Link } from "react-router";
import { EmptyState } from "@/components/common";

export default function NotFoundPage() {
  return (
    <EmptyState
      icon={Compass}
      title="找不到這個頁面"
      description="網址可能已變更，或這個項目已被合併。"
      action={
        <Link to="/" className="text-[13.5px] text-accent hover:underline">
          回到總覽
        </Link>
      }
    />
  );
}
