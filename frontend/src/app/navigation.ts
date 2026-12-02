import {
  BriefcaseBusiness,
  Clapperboard,
  FileText,
  GraduationCap,
  Images,
  LayoutTemplate,
  Mail,
  Megaphone,
  MessageSquare,
  PenLine,
  Users,
  Wallet,
  type LucideIcon,
} from 'lucide-react';

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  /** Раздел ещё не реализован — маршрут ведёт на чистую заглушку. */
  soon?: boolean;
}

export interface NavGroup {
  label?: string;
  items: NavItem[];
}

/** 6 сценариев — коды строго по api-contracts.md §5. */
export const SCENARIOS: { code: string; label: string; icon: LucideIcon }[] = [
  { code: 'text_edit', label: 'Тексты и редактура', icon: PenLine },
  { code: 'social_post', label: 'Посты для соцсетей', icon: Megaphone },
  { code: 'image_card', label: 'Изображения и карточки', icon: LayoutTemplate },
  { code: 'video_script', label: 'Сценарий видеоролика', icon: Clapperboard },
  { code: 'doc_analysis', label: 'Анализ .txt / .md', icon: FileText },
  { code: 'business_email', label: 'Деловое письмо', icon: Mail },
];

export const NAV: NavGroup[] = [
  { items: [{ to: '/chat', label: 'Свободный чат', icon: MessageSquare }] },
  {
    label: 'Сценарии',
    items: SCENARIOS.map((s) => ({ to: `/scenarios/${s.code}`, label: s.label, icon: s.icon, soon: true })),
  },
  {
    label: 'Инструменты',
    items: [
      { to: '/images', label: 'Изображения и галерея', icon: Images, soon: true },
      { to: '/academy', label: 'Академия v0.1', icon: GraduationCap, soon: true },
    ],
  },
  {
    label: 'Пространство',
    items: [
      { to: '/workspace/members', label: 'Участники и инвайты', icon: Users, soon: true },
      { to: '/workspace/usage', label: 'Расходы', icon: Wallet, soon: true },
    ],
  },
];

export const WorkspaceIcon = BriefcaseBusiness;

export function sectionTitle(pathname: string): string {
  for (const g of NAV) {
    for (const i of g.items) {
      if (pathname === i.to || pathname.startsWith(`${i.to}/`)) {
        return g.label ? `${g.label} · ${i.label}` : i.label;
      }
    }
  }
  return 'NOVA LAB';
}
