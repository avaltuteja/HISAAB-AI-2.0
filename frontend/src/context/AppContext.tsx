import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { api } from '../api/client';

export type NavTab = 'overview' | 'invoices' | 'customers' | 'risk' | 'collection' | 'reconciliation' | 'transactions' | 'investigations' | 'analytics' | 'reports' | 'settings';

interface AppContextType {
  activeTab: NavTab;
  setActiveTab: (tab: NavTab) => void;
  selectedTransactionId: string | null;
  setSelectedTransactionId: (id: string | null) => void;
  openInvestigation: (id: string) => void;
  globalSearch: string;
  setGlobalSearch: (term: string) => void;
  backendHealthy: boolean;
  backendVersion: string | null;
  activeRecordCount: number;
  isCheckingHealth: boolean;
  checkHealth: () => Promise<void>;
  sidebarCollapsed: boolean;
  setSidebarCollapsed: React.Dispatch<React.SetStateAction<boolean>>;
  mobileSidebarOpen: boolean;
  setMobileSidebarOpen: React.Dispatch<React.SetStateAction<boolean>>;
  dataRefreshKey: number;
  triggerDataRefresh: () => void;
}

const AppContext = createContext<AppContextType | undefined>(undefined);

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [activeTab, setActiveTab] = useState<NavTab>('overview');
  const [selectedTransactionId, setSelectedTransactionId] = useState<string | null>(null);
  const [globalSearch, setGlobalSearch] = useState<string>('');
  const [backendHealthy, setBackendHealthy] = useState<boolean>(true);
  const [backendVersion, setBackendVersion] = useState<string | null>(null);
  const [activeRecordCount, setActiveRecordCount] = useState<number>(0);
  const [isCheckingHealth, setIsCheckingHealth] = useState<boolean>(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState<boolean>(false);
  const [dataRefreshKey, setDataRefreshKey] = useState<number>(0);

  const triggerDataRefresh = useCallback(() => {
    setDataRefreshKey(k => k + 1);
  }, []);

  const checkHealth = useCallback(async () => {
    setIsCheckingHealth(true);
    try {
      const res = await api.getHealth();
      setBackendHealthy(true);
      setBackendVersion(res.engine_version);
      setActiveRecordCount(res.active_records);
    } catch {
      setBackendHealthy(false);
    } finally {
      setIsCheckingHealth(false);
    }
  }, []);

  useEffect(() => {
    checkHealth();
    const interval = setInterval(checkHealth, 30000);
    return () => clearInterval(interval);
  }, [checkHealth]);

  const openInvestigation = useCallback((id: string) => {
    setSelectedTransactionId(id);
    setActiveTab('investigations');
  }, []);

  return (
    <AppContext.Provider
      value={{
        activeTab,
        setActiveTab,
        selectedTransactionId,
        setSelectedTransactionId,
        openInvestigation,
        globalSearch,
        setGlobalSearch,
        backendHealthy,
        backendVersion,
        activeRecordCount,
        isCheckingHealth,
        checkHealth,
        sidebarCollapsed,
        setSidebarCollapsed,
        mobileSidebarOpen,
        setMobileSidebarOpen,
        dataRefreshKey,
        triggerDataRefresh
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export function useApp(): AppContextType {
  const context = useContext(AppContext);
  if (!context) {
    throw new Error('useApp must be used within an AppProvider');
  }
  return context;
}
