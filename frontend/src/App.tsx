import React from 'react';
import { ToastProvider } from './context/ToastContext';
import { AppProvider, useApp } from './context/AppContext';
import { Sidebar } from './components/Sidebar';
import { TopNavigation } from './components/TopNavigation';

import { TransactionExplorer } from './views/TransactionExplorer';
import { InvestigationWorkspace } from './views/InvestigationWorkspace';
import { ReconciliationWorkflow } from './views/ReconciliationWorkflow';
import { ReceivablesWorkspace } from './views/ReceivablesWorkspace';
import { PageErrorBoundary } from './components/PageErrorBoundary';

const MainLayout: React.FC = () => {
  const { activeTab, sidebarCollapsed } = useApp();

  const renderActiveView = () => {
    switch (activeTab) {
      case 'overview':
      case 'invoices':
      case 'customers':
      case 'risk':
      case 'collection':
        return <ReceivablesWorkspace />;
      case 'transactions':
        return <TransactionExplorer />;
      case 'investigations':
        return <InvestigationWorkspace />;
      case 'reconciliation':
        return <ReconciliationWorkflow />;
      case 'reports':
      case 'analytics':
      case 'settings':
        return <ReceivablesWorkspace />;
      default:
        return <ReceivablesWorkspace />;
    }
  };

  return (
    <div className="min-h-screen bg-[#080B12] text-[#F3F5FA] flex">
      {/* Sidebar Navigation */}
      <Sidebar />

      {/* Main App Container */}
      <div
        className={`flex-1 flex flex-col min-w-0 transition-all duration-300 ${
          sidebarCollapsed ? 'lg:pl-20' : 'lg:pl-64'
        }`}
      >
        {/* Top Header */}
        <TopNavigation />

        {/* Content Body */}
        <main className="flex-1 pt-20 pb-12 overflow-y-auto">
          <PageErrorBoundary key={activeTab}>{renderActiveView()}</PageErrorBoundary>
        </main>
      </div>
    </div>
  );
};

export default function App() {
  return (
    <ToastProvider>
      <AppProvider>
        <MainLayout />
      </AppProvider>
    </ToastProvider>
  );
}
