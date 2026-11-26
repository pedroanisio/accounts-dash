// Names the type check cannot find by itself. Nothing here runs, and nothing loads this file:
// it only tells `tsc -p jsconfig.json` what is already there when the scripts start.

/** Set by web/icons.js, which runs before the page's modules. */
interface Window {
  SERVICE_ICONS?: import('../web/js/types.js').ServiceIcons;
}

/** The part of Chrome's extension API that extension/worker.js uses. */
declare namespace chrome {
  namespace tabs {
    interface Tab {
      id?: number;
      windowId: number;
      url?: string;
      pendingUrl?: string;
      incognito: boolean;
      lastAccessed?: number;
      status?: string;
      discarded?: boolean;
    }
    function query(filter: object): Promise<Tab[]>;
    function update(tabId: number | undefined, change: { url?: string, active?: boolean }): Promise<Tab | undefined>;
    function remove(tabId: number): Promise<void>;
    type Updated = (tabId: number, change: { status?: string }, tab: Tab) => void;
    const onUpdated: {
      addListener(listener: Updated): void;
      removeListener(listener: Updated): void;
    };
  }
  namespace scripting {
    function executeScript<Args extends unknown[], Result>(injection: {
      target: { tabId: number }, func: (...args: Args) => Result, args: Args,
    }): Promise<{ result?: Awaited<Result> }[]>;
  }
  namespace permissions {
    function contains(permissions: { origins: string[] }): Promise<boolean>;
    function request(permissions: { origins: string[] }): Promise<boolean>;
  }
  namespace action {
    function setBadgeText(details: { text: string }): Promise<void>;
    const onClicked: {
      addListener(listener: () => void): void;
    };
  }
  namespace windows {
    function update(windowId: number, change: { focused?: boolean }): Promise<unknown>;
  }
  namespace webNavigation {
    interface Details {
      tabId: number;
      frameId: number;
      url: string;
    }
    const onBeforeNavigate: {
      addListener(listener: (details: Details) => void, filter?: { url: object[] }): void;
    };
  }
}
