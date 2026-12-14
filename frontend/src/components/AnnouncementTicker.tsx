import React, { useEffect, useState } from "react";
import { Megaphone } from "lucide-react";
import { apiRequest } from "../services/api";

export const AnnouncementTicker: React.FC = () => {
  const [items, setItems] = useState<any[]>([]);

  useEffect(() => {
    apiRequest("/public/important-announcements").then((d) => setItems(d.announcements || [])).catch(() => {});
  }, []);

  if (items.length === 0) return null;

  return (
    <div className="fixed inset-x-0 bottom-0 z-50 border-t border-royal/50 bg-navy text-white shadow-2xl">
      <div className="flex items-center gap-3 overflow-hidden px-3 py-2.5">
        <span className="flex shrink-0 items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-blue-200">
          <Megaphone className="h-3.5 w-3.5" /> Notice
        </span>
        <div className="relative flex-1 overflow-hidden">
          <div className="animate-vemu-marquee gap-12 text-xs font-medium text-blue-50">
            {items.map((a: any) => (
              <span key={a.id} className="inline-flex items-center gap-2">
                <span className="h-1.5 w-1.5 rounded-full bg-[#6FB2FF]" />
                <strong className="font-semibold">{a.title}:</strong> {a.body}
                {a.expires_at && <span className="text-[10px] text-blue-300">(Valid until {a.expires_at.slice(0, 10)})</span>}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
