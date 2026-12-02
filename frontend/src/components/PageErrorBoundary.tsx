import React from 'react';

type Props = { children: React.ReactNode };
type State = { failed: boolean };

export class PageErrorBoundary extends React.Component<Props, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error('Workspace page render failed', error, info.componentStack);
  }

  render() {
    if (this.state.failed) {
      return (
        <section role="alert" className="mx-auto m-6 max-w-3xl rounded-2xl border border-rose-400/30 bg-rose-950/30 p-6 text-slate-100">
          <h2 className="text-lg font-semibold">This page could not be displayed</h2>
          <p className="mt-2 text-sm text-slate-300">The rest of HISAAB AI is still available. Try another page or reload this workspace.</p>
          <button className="mt-4 rounded-lg border border-slate-500 px-3 py-2 text-sm hover:bg-slate-800" onClick={() => this.setState({ failed: false })}>Try again</button>
        </section>
      );
    }
    return this.props.children;
  }
}
