import React from 'react';
import {
  LayoutDashboard,
  ArrowLeftRight,
  GitCompare,
  SearchCode,
  BarChart3,
  Settings,
  ChevronLeft,
  ChevronRight,
  Building2,
  ShieldCheck,
  X,
  Users,
  FileText,
  BrainCircuit,
  ClipboardList
} from 'lucide-react';
import { useApp, NavTab } from '../context/AppContext';

interface NavItem {
  id: NavTab;
  label: string;
  icon: React.ElementType;
  badge?: string | number;
}

export const Sidebar: React.FC = () => {
  const {
    activeTab,
    setActiveTab,
    sidebarCollapsed,
    setSidebarCollapsed,
    mobileSidebarOpen,
    setMobileSidebarOpen,
    activeRecordCount
  } = useApp();

  const navItems: NavItem[] = [
    { id: 'overview', label: 'Overview', icon: LayoutDashboard },
    { id: 'invoices', label: 'Invoices', icon: FileText },
    { id: 'customers', label: 'Customers', icon: Users },
    { id: 'risk', label: 'AI Risk Intelligence', icon: BrainCircuit },
    { id: 'collection', label: 'Collection Centre', icon: ClipboardList },
    { id: 'reconciliation', label: 'Reconciliation', icon: GitCompare },
    { id: 'transactions', label: 'Reconciliation ledger', icon: ArrowLeftRight, badge: activeRecordCount > 0 ? activeRecordCount : undefined },
    { id: 'investigations', label: 'Investigations', icon: SearchCode },
    { id: 'reports', label: 'Reports & Analytics', icon: BarChart3 },
    { id: 'settings', label: 'Settings', icon: Settings },
  ];

  const handleNavClick = (tab: NavTab) => {
    setActiveTab(tab);
    setMobileSidebarOpen(false);
  };

  return (
    <>
      {/* Mobile Backdrop */}
      {mobileSidebarOpen && (
        <div
          className="fixed inset-0 bg-black/70 backdrop-blur-sm z-40 lg:hidden transition-opacity"
          onClick={() => setMobileSidebarOpen(false)}
        />
      )}

      {/* Sidebar Container */}
      <aside
        className={`fixed top-0 bottom-0 left-0 z-50 flex flex-col bg-[#0D111B] border-r border-[#252D3B] transition-all duration-300 ease-in-out
          ${sidebarCollapsed ? 'w-20' : 'w-64'}
          ${mobileSidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}
        `}
      >
        {/* Brand Header */}
        <div className="flex items-center justify-between h-20 px-4 border-b border-[#252D3B]/80">
          <div
            onClick={() => handleNavClick('overview')}
            className="flex items-center gap-3 cursor-pointer group select-none min-w-0"
          >
            {/* Geometric Ledger Logo */}
            <div className="w-10 h-10 rounded-xl bg-[#111827] border border-[#252D3B] flex items-center justify-center shrink-0 shadow-lg group-hover:border-[#6485FF]/50 transition-colors">
              <svg width="24" height="24" viewBox="0 0 48 48" fill="none">
                <line x1="14" y1="10" x2="14" y2="38" stroke="#6485FF" strokeWidth="4" strokeLinecap="round"/>
                <line x1="34" y1="10" x2="34" y2="38" stroke="#35D6B0" strokeWidth="4" strokeLinecap="round"/>
                <line x1="14" y1="24" x2="34" y2="24" stroke="#F3F5FA" strokeWidth="2.5" strokeDasharray="2 2"/>
                <circle cx="24" cy="24" r="3.5" fill="#6485FF" stroke="#F3F5FA" strokeWidth="1.5"/>
              </svg>
            </div>

            {!sidebarCollapsed && (
              <div className="flex flex-col min-w-0">
                <div className="flex items-baseline gap-1.5">
                  <span className="font-bold text-base tracking-wider text-[#F3F5FA]">HISAAB</span>
                  <span className="text-xs font-semibold px-1.5 py-0.2 rounded bg-[#6485FF]/20 text-[#6485FF] border border-[#6485FF]/30">AI</span>
                  <span className="text-[10px] text-[#94A3B8] font-hindi opacity-80">हिसाबAI</span>
                </div>
                <span className="text-[10px] text-[#94A3B8] tracking-tight truncate mt-0.5">
                  Predict. Remind. Collect. Reconcile.
                </span>
              </div>
            )}
          </div>

          {/* Mobile close button */}
          <button
            onClick={() => setMobileSidebarOpen(false)}
            className="lg:hidden text-[#94A3B8] hover:text-[#F3F5FA] p-1.5 rounded-lg hover:bg-[#161F33]"
            aria-label="Close sidebar"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Navigation Items */}
        <nav className="flex-1 py-5 px-3 space-y-1.5 overflow-y-auto">
          {navItems.map(item => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;

            return (
              <button
                key={item.id}
                onClick={() => handleNavClick(item.id)}
                title={sidebarCollapsed ? item.label : undefined}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl font-medium text-sm transition-all duration-200 group relative
                  ${isActive
                    ? 'bg-[#161F33] text-[#F3F5FA] border border-[#2B3852] shadow-sm'
                    : 'text-[#94A3B8] hover:text-[#F3F5FA] hover:bg-[#111827] border border-transparent'
                  }
                  ${sidebarCollapsed ? 'justify-center' : 'justify-start'}
                `}
              >
                {/* Active indicator bar */}
                {isActive && (
                  <span className="absolute left-0 top-2 bottom-2 w-1 bg-[#6485FF] rounded-r-full shadow-[0_0_8px_#6485FF]" />
                )}

                <Icon
                  className={`w-5 h-5 shrink-0 transition-colors ${
                    isActive ? 'text-[#6485FF]' : 'text-[#94A3B8] group-hover:text-[#F3F5FA]'
                  }`}
                />

                {!sidebarCollapsed && (
                  <span className="truncate flex-1 text-left">{item.label}</span>
                )}

                {!sidebarCollapsed && item.badge !== undefined && (
                  <span className={`text-[10px] font-mono font-medium px-2 py-0.5 rounded-full ${
                    item.id === 'investigations'
                      ? 'bg-[#F59E0B]/15 text-[#FBBF24] border border-[#F59E0B]/30'
                      : 'bg-[#1F2735] text-[#94A3B8]'
                  }`}>
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Desktop Collapse Toggle */}
        <div className="hidden lg:flex justify-end px-3 py-2 border-t border-[#252D3B]/60">
          <button
            onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
            className="p-1.5 rounded-lg text-[#94A3B8] hover:text-[#F3F5FA] hover:bg-[#161F33] transition-colors"
            title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {sidebarCollapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        {/* Workspace & Auditor Profile */}
        <div className="p-3 border-t border-[#252D3B] bg-[#0A0E17]/80">
          <div className={`flex items-center gap-3 p-2 rounded-xl bg-[#111827] border border-[#252D3B] ${sidebarCollapsed ? 'justify-center' : ''}`}>
            <div className="w-8 h-8 rounded-lg bg-[#161F33] border border-[#2A374E] flex items-center justify-center shrink-0">
              <Building2 className="w-4 h-4 text-[#35D6B0]" />
            </div>

            {!sidebarCollapsed && (
              <div className="flex flex-col min-w-0 flex-1">
                <span className="text-xs font-semibold text-[#F3F5FA] truncate">HISAAB Demo Workspace</span>
                <span className="text-[10px] text-[#94A3B8] truncate flex items-center gap-1">
                  <ShieldCheck className="w-3 h-3 text-[#10B981] inline" />
                  Local synthetic demo
                </span>
              </div>
            )}
          </div>
        </div>
      </aside>
    </>
  );
};
