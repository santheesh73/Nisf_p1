import { Component } from "react";

// Last line of defence: a render error shows a recovery screen instead of a blank page.
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error("Unhandled UI error", error, info?.componentStack);
  }

  reset = () => this.setState({ error: null });

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <main role="alert" className="flex min-h-[60vh] items-center justify-center px-4">
        <div className="max-w-md rounded-2xl border border-rose-300 bg-white/85 p-6 text-center shadow-xl shadow-slate-900/10">
          <h1 className="text-2xl font-black text-[#343449]">Something went wrong</h1>
          <p className="mt-3 text-sm leading-6 text-[#5d6078]">
            The page hit an unexpected error. Your work on the server is safe. Try again, or reload the app.
          </p>
          <div className="mt-5 flex justify-center gap-3">
            <button
              type="button"
              onClick={this.reset}
              className="rounded-xl border border-slate-400/80 px-4 py-2 text-sm font-semibold text-[#343449] focus-visible:ring-4 focus-visible:ring-slate-400/30"
            >
              Try again
            </button>
            <button
              type="button"
              onClick={() => window.location.assign("/")}
              className="rounded-xl bg-[#2f3044] px-4 py-2 text-sm font-semibold text-white focus-visible:ring-4 focus-visible:ring-slate-400/30"
            >
              Go home
            </button>
          </div>
        </div>
      </main>
    );
  }
}
