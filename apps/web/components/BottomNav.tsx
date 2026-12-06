"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CameraIcon, HomeIcon, ListIcon, SlidersIcon } from "./Icons";

const items = [
  { href: "/", label: "Today", Icon: HomeIcon, match: (path: string) => path === "/" },
  {
    href: "/meals",
    label: "Meals",
    Icon: ListIcon,
    match: (path: string) => path.startsWith("/meals"),
  },
  {
    href: "/capture",
    label: "Log meal",
    Icon: CameraIcon,
    match: (path: string) => path.startsWith("/capture"),
    capture: true,
  },
  {
    href: "/settings",
    label: "Settings",
    Icon: SlidersIcon,
    match: (path: string) => path.startsWith("/settings"),
  },
];

export function BottomNav() {
  const pathname = usePathname() ?? "/";

  // The meal review screen is a sub-page with its own back link and a fixed
  // save bar. Hiding the tab bar keeps the edit controls usable on small
  // screens.
  if (pathname.startsWith("/meals/")) return null;

  return (
    <nav className="bottomNav" aria-label="Primary">
      {items.map(({ href, label, Icon, match, capture }) => {
        const active = match(pathname);
        return (
          <Link
            key={href}
            href={href}
            className={`navItem${capture ? " navCapture" : ""}`}
            aria-current={active ? "page" : undefined}
            aria-label={label}
          >
            <span className="navIconWrap">
              <Icon size={capture ? 22 : 21} />
            </span>
            <span>{label}</span>
          </Link>
        );
      })}
    </nav>
  );
}
