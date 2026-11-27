import { Leaf, LayoutDashboard, MessageCircle, Users, type LucideIcon } from "lucide-react";

export interface NavItem {
  to: string;
  labelKey: "nav.dashboard" | "nav.family" | "nav.chat" | "nav.impact";
  icon: LucideIcon;
}

/** The four top-bar sections, in order (docs/FRONTEND_PLAN.md §2). */
export const NAV_ITEMS: readonly NavItem[] = [
  { to: "/dashboard", labelKey: "nav.dashboard", icon: LayoutDashboard },
  { to: "/family", labelKey: "nav.family", icon: Users },
  { to: "/chat", labelKey: "nav.chat", icon: MessageCircle },
  { to: "/impact", labelKey: "nav.impact", icon: Leaf },
];
