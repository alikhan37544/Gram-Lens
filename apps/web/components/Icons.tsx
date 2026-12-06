import type { ReactNode } from "react";

export interface IconProps {
  size?: number;
  className?: string;
  title?: string;
}

interface BaseProps extends IconProps {
  children: ReactNode;
}

function Icon({ size = 20, className, title, children }: BaseProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      focusable="false"
    >
      {title ? <title>{title}</title> : null}
      {children}
    </svg>
  );
}

export function HomeIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M3.5 10.6 12 3.5l8.5 7.1" />
      <path d="M5.8 9.4V20.5h12.4V9.4" />
      <path d="M9.5 20.5v-5.8h5v5.8" />
    </Icon>
  );
}

export function ListIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M9 6h11M9 12h11M9 18h11" />
      <path d="M4 6h.01M4 12h.01M4 18h.01" />
    </Icon>
  );
}

export function CameraIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M4 8.2h3.2l1.5-2.2h6.6l1.5 2.2H20v11H4z" />
      <circle cx="12" cy="13.2" r="3.6" />
    </Icon>
  );
}

export function SlidersIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M4 7h9M17.5 7H20M4 17h2.5M11 17h9" />
      <circle cx="15" cy="7" r="2.2" />
      <circle cx="8.5" cy="17" r="2.2" />
    </Icon>
  );
}

export function PlusIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M12 5v14M5 12h14" />
    </Icon>
  );
}

export function MinusIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M5 12h14" />
    </Icon>
  );
}

export function ChevronLeftIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="m14.5 5-7 7 7 7" />
    </Icon>
  );
}

export function ChevronRightIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="m9.5 5 7 7-7 7" />
    </Icon>
  );
}

export function RefreshIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M20 11.2a8 8 0 1 0-2.2 6.1" />
      <path d="M20 4.5v6.7h-6.7" />
    </Icon>
  );
}

export function TrashIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13" />
      <path d="M10.5 11v5.5M13.5 11v5.5" />
    </Icon>
  );
}

export function SearchIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <circle cx="10.5" cy="10.5" r="6.5" />
      <path d="m15.4 15.4 4.6 4.6" />
    </Icon>
  );
}

export function CheckIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="m5 12.5 4.2 4.2L19 7" />
    </Icon>
  );
}

export function XIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M6 6l12 12M18 6 6 18" />
    </Icon>
  );
}

export function SparklesIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="m11 3 1.7 4.9L17.6 9.6l-4.9 1.7L11 16.2l-1.7-4.9L4.4 9.6l4.9-1.7Z" />
      <path d="m18.5 15 .8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8Z" />
    </Icon>
  );
}

export function InfoIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v5.5M12 7.6h.01" />
    </Icon>
  );
}

export function AlertIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M10.3 4.1 2.8 17.3A2 2 0 0 0 4.5 20h15a2 2 0 0 0 1.7-2.7L13.7 4.1a2 2 0 0 0-3.4 0Z" />
      <path d="M12 9v4.5M12 17h.01" />
    </Icon>
  );
}

export function LockIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <rect x="4.5" y="10" width="15" height="10.5" rx="2.3" />
      <path d="M8 10V7.5a4 4 0 0 1 8 0V10M12 14v2.8" />
    </Icon>
  );
}

export function DownloadIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M12 3.5v12M8 11.5l4 4 4-4" />
      <path d="M4 17.5v3h16v-3" />
    </Icon>
  );
}

export function PlateIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <circle cx="12" cy="12" r="9" />
      <circle cx="12" cy="12" r="5.4" />
    </Icon>
  );
}

export function BowlIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M3.8 11h16.4a8.2 8.2 0 0 1-16.4 0Z" />
      <path d="M9.2 7.2c0-1.1 1.1-1.2 1.1-2.4M13.7 7.2c0-1.1 1.1-1.2 1.1-2.4" />
    </Icon>
  );
}

export function LeafIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M20 4.5C11 4.5 5 9.4 5 15.4a4.1 4.1 0 0 0 4.1 4.1c6 0 10.9-6 10.9-15Z" />
      <path d="M4 21c1.8-6.6 5.8-10.6 12-12.6" />
    </Icon>
  );
}

export function ScaleIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <rect x="3.5" y="4.5" width="17" height="15" rx="3" />
      <circle cx="12" cy="12" r="4.2" />
      <path d="M12 9.2V12l2 1.3" />
    </Icon>
  );
}

export function TagIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M20 12.7 12.7 20 4 11.3V4h7.3Z" />
      <circle cx="8.4" cy="8.4" r="1.2" />
    </Icon>
  );
}

export function ImageIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <rect x="3.5" y="4.5" width="17" height="15" rx="2.5" />
      <circle cx="8.6" cy="9.4" r="1.6" />
      <path d="m4.5 17 5-5 4 4 2.5-2.5 4.5 4.5" />
    </Icon>
  );
}

export function EyeOffIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M3 3l18 18" />
      <path d="M10.6 6.3A9.8 9.8 0 0 1 12 6.2c5.5 0 9 5.8 9 5.8a17 17 0 0 1-2.4 3.1M6.3 7.5A17.6 17.6 0 0 0 3 12s3.5 5.8 9 5.8a9.4 9.4 0 0 0 3.8-.8" />
      <path d="M9.9 10a3 3 0 0 0 4.2 4.2" />
    </Icon>
  );
}

export function LogOutIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M14 4.5H5.5v15H14" />
      <path d="M11 12h10M17.5 8.5 21 12l-3.5 3.5" />
    </Icon>
  );
}

export function ShieldIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M12 3.2 20 6v5.6c0 4.7-3.4 8.1-8 9.2-4.6-1.1-8-4.5-8-9.2V6Z" />
      <path d="m8.8 12 2.1 2.1 4.4-4.4" />
    </Icon>
  );
}

export function PauseIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <rect x="6.5" y="4.5" width="4" height="15" rx="1.2" />
      <rect x="13.5" y="4.5" width="4" height="15" rx="1.2" />
    </Icon>
  );
}

export function WifiOffIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="m3 3 18 18" />
      <path d="M8.6 8.7A11.6 11.6 0 0 1 12 8.2c4.2 0 7.8 2.3 9 4.6a14 14 0 0 1-2.8 3.2M5.4 12a13 13 0 0 1 1.7-1.8" />
      <path d="M9.8 15.1a5.2 5.2 0 0 1 4.6.2M12 19h.01" />
    </Icon>
  );
}

export function ClockIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5.3l3.4 2" />
    </Icon>
  );
}

export function UtensilsIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M7 3v7a2 2 0 0 0 4 0V3M9 10v11" />
      <path d="M17 3c-2 2-2 5.7 0 7.8V21" />
    </Icon>
  );
}
