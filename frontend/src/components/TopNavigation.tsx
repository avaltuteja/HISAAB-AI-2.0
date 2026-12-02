import React, { useState, useRef, useEffect } from 'react';
import {
  Search,
  Calendar,
  Bell,
  Play,
  Menu,
  AlertCircle,
  RefreshCw
} from 'lucide-react';
import { useApp } from '../context/AppContext';

export const TopNavigation: React.FC = () => {
  const {
    activeTab,
    setActiveTab,
    globalSearch,
    setGlobalSearch,
    backendHealthy,
    backendVersion,
    isCheckingHealth,
    checkHealth,
    sidebarCollapsed,
    setMobileSidebarOpen
  } = useApp();

  const [notificationOpen, setNotificationOpen] = useState(false);
  const [reminders, setReminders] = useState<Array<{id:number;invoice_id:number;subject?:string;customer_name?:string;status:string;scheduled_for:string}>>([]);
  const [todayLabel] = useState(() => new Intl.DateTimeFormat('en-IN',{day:'2-digit',month:'short',year:'numeric',timeZone:'Asia/Kolkata'}).format(new Date()));
  const notificationRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let alive=true;
    const fetchReminders=()=>fetch('/api/reminders?status=queued').then(r=>r.ok?r.json():[]).then((rows:unknown)=>{if(alive)setReminders(Array.isArray(rows)?rows:[]);}).catch(()=>{if(alive)setReminders([]);});
    void fetchReminders();
    const timer=window.setInterval(fetchReminders,60000);
    return()=>{alive=false;window.clearInterval(timer);};
  },[]);

  // Close notifications on click outside
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (notificationRef.current && !notificationRef.current.contains(e.target as Node)) {
        setNotificationOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Keyboard shortcut '/' to focus search
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === '/' && document.activeElement !== searchInputRef.current) {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  const getPageTitle = () => {
    switch (activeTab) {
      case 'overview': return 'Overview Dashboard';
      case 'invoices': return 'Invoices';
      case 'customers': return 'Customers';
      case 'risk': return 'AI Risk Intelligence';
      case 'collection': return 'Collection Centre';
      case 'transactions': return 'Transaction Explorer';
      case 'reconciliation': return 'Reconciliation Engine';
      case 'investigations': return 'Investigation Workspace';
      case 'analytics':
      case 'reports': return 'Reports & Analytics';
      case 'settings': return 'System Settings';
      default: return 'Reconciliation';
    }
  };

  return (
    <header
      className={`fixed top-0 right-0 z-30 h-20 bg-[#080B12]/90 backdrop-blur-md border-b border-[#252D3B] transition-all duration-300 flex items-center justify-between px-4 sm:px-8
        ${sidebarCollapsed ? 'left-0 lg:left-20' : 'left-0 lg:left-64'}
      `}
    >
      {/* Left: Mobile Toggle & Page Context */}
      <div className="flex items-center gap-4 min-w-0">
        <button
          onClick={() => setMobileSidebarOpen(true)}
          className="lg:hidden p-2 rounded-xl text-[#94A3B8] hover:text-[#F3F5FA] hover:bg-[#111827] border border-[#252D3B]"
          aria-label="Open sidebar"
        >
          <Menu className="w-5 h-5" />
        </button>

        <div className="flex flex-col min-w-0">
          <div className="flex items-center gap-2 text-xs text-[#94A3B8]">
            <span>HISAAB AI</span>
            <span>/</span>
            <span className="text-[#6485FF] font-medium capitalize">{activeTab}</span>
          </div>
          <h1 className="text-base sm:text-lg font-semibold text-[#F3F5FA] tracking-tight truncate">
            {getPageTitle()}
          </h1>
        </div>
      </div>

      {/* Middle & Right Actions */}
      <div className="flex items-center gap-3 sm:gap-4">
        {/* Global Search Bar */}
        <div className="relative hidden md:block w-52 lg:w-72">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[#94A3B8]" />
          <input
            ref={searchInputRef}
            type="text"
            value={globalSearch}
            onChange={(e) => {
              setGlobalSearch(e.target.value);
              if (activeTab !== 'transactions' && activeTab !== 'investigations') {
                setActiveTab('transactions');
              }
            }}
            placeholder="Search reconciliation records... (/)"
            className="w-full bg-[#111827] border border-[#252D3B] rounded-xl pl-9 pr-8 py-2 text-xs text-[#F3F5FA] placeholder-[#64748B] focus:outline-none focus:border-[#6485FF] transition-all"
          />
          {globalSearch && (
            <button
              onClick={() => setGlobalSearch('')}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs text-[#94A3B8] hover:text-white"
            >
              ×
            </button>
          )}
        </div>

        {/* Date Context Badge */}
        <div className="hidden xl:flex items-center gap-2 px-3 py-1.5 rounded-xl bg-[#111827] border border-[#252D3B] text-xs text-[#94A3B8]">
          <Calendar className="w-3.5 h-3.5 text-[#6485FF]" />
          <span className="font-mono">{todayLabel}</span>
          <span className="w-1.5 h-1.5 rounded-full bg-[#10B981]" />
        </div>

        {/* Live Backend Connection Badge */}
        <div
          onClick={() => checkHealth()}
          title={backendHealthy ? `FastAPI connected (v${backendVersion || '2.4.0'})` : 'FastAPI disconnected. Click to retry'}
          className={`flex items-center gap-2 px-2.5 py-1.5 rounded-xl border text-xs cursor-pointer transition-all ${
            backendHealthy
              ? 'bg-[#10B981]/10 text-[#34D399] border-[#10B981]/30 hover:bg-[#10B981]/20'
              : 'bg-[#EF4444]/10 text-[#F87171] border-[#EF4444]/30 hover:bg-[#EF4444]/20'
          }`}
        >
          <span className={`w-2 h-2 rounded-full ${backendHealthy ? 'bg-[#10B981] animate-pulse' : 'bg-[#EF4444]'}`} />
          <span className="hidden sm:inline font-mono text-[11px]">
            {isCheckingHealth ? 'Pinging...' : backendHealthy ? 'API Live' : 'API Offline'}
          </span>
          <RefreshCw className={`w-3 h-3 ${isCheckingHealth ? 'animate-spin' : ''}`} />
        </div>

        {/* Notifications Dropdown */}
        <div className="relative" ref={notificationRef}>
          <button
            onClick={() => setNotificationOpen(!notificationOpen)}
            className="p-2 rounded-xl bg-[#111827] text-[#94A3B8] hover:text-[#F3F5FA] hover:bg-[#161F33] border border-[#252D3B] transition-colors relative"
            aria-label="Notifications"
          >
            <Bell className="w-4 h-4" />
            {reminders.length>0&&<span className="absolute -right-1 -top-1 min-w-4 rounded-full bg-amber-400 px-1 text-[9px] font-bold text-slate-900">{reminders.length>9?'9+':reminders.length}</span>}
          </button>

          {notificationOpen && (
            <div className="absolute right-0 mt-3 w-80 sm:w-96 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-2xl p-4 z-50 animate-in fade-in slide-in-from-top-2">
              <div className="flex items-center justify-between pb-3 border-b border-[#252D3B]">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold text-[#F3F5FA]">Queued reminders</span>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#F59E0B]/20 text-[#FBBF24]">
                    {reminders.length} local
                  </span>
                </div>
                <button
                  onClick={() => setNotificationOpen(false)}
                  className="text-[11px] text-[#6485FF] hover:underline"
                >
                  Close
                </button>
              </div>

              <div className="py-2 space-y-2">
                {reminders.slice(0,5).map((item) => (
                  <div
                    key={item.id}
                    onClick={() => {
                      setNotificationOpen(false);
                      setActiveTab('collection');
                    }}
                    className="p-2.5 rounded-xl bg-[#161F33] hover:bg-[#1A2640] border border-[#26334D] cursor-pointer transition-all group"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5">
                        <AlertCircle className="w-3.5 h-3.5 text-[#F59E0B]" />
                        <span className="text-xs font-medium text-[#F3F5FA] group-hover:text-[#6485FF] transition-colors">
                          {item.subject || `Invoice #${item.invoice_id} reminder`}
                        </span>
                      </div>
                      <span className="text-[10px] text-[#64748B] font-mono">{new Date(item.scheduled_for).toLocaleDateString('en-IN')}</span>
                    </div>
                    <p className="text-[11px] text-[#94A3B8] mt-1 leading-relaxed">
                      {item.customer_name || 'Scheduled local preview'} · {item.status}
                    </p>
                  </div>
                ))}
                {!reminders.length&&<p className="p-4 text-xs text-slate-500">No queued reminder previews. Run the reminder scheduler from Collection Centre.</p>}
              </div>

              <div className="pt-2 border-t border-[#252D3B] text-center">
                <button
                  onClick={() => {
                    setNotificationOpen(false);
                    setActiveTab('collection');
                  }}
                  className="text-xs text-[#6485FF] hover:underline font-medium flex items-center justify-center gap-1 w-full"
                >
                  Open Collection Centre
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Primary Action Button */}
        <button
          onClick={() => setActiveTab(activeTab==='reconciliation'?'overview':'reconciliation')}
          className="flex items-center gap-2 rounded-xl bg-emerald-400 px-3.5 py-2 text-xs font-semibold text-[#071511] transition hover:bg-emerald-300"
        >
          <Play className="h-3.5 w-3.5 fill-current" />
          <span className="hidden sm:inline">{activeTab==='reconciliation'?'Overview':'Reconcile'}</span>
        </button>
      </div>
    </header>
  );
};
