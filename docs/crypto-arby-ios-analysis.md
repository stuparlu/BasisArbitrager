# Crypto Arby (iOS) — features, schema, architecture

Source read: `/home/luka/Downloads/Compressed/iOS-crypto-arbitrage-app-main` (author: Luka Stupar, university project, proof of concept).
About 5,650 lines of Swift in `Crypto Arby/Crypto Arby/` (the rest of the 110 MB is CocoaPods in `Pods/`). iOS 16.4+, SwiftUI + MVVM, Core Data, Firebase Auth, swift-hive (Swift Package) for Hive signing.

## 1. What the app does

It polls exchanges directly (no aggregator) for user-selected pairs, detects arbitrage, notifies, and can auto-trade.

| Area | Feature |
|---|---|
| **Prices tab** | Live bid/ask for one pair across all 5 venues, refreshed every 30 s. Pair chosen via search; the choice is remembered. |
| **Opportunities tab** | Create and manage watchers of two kinds: **cross-exchange** (one pair, 2+ exchanges) and **circular/triangular** (a chain of pairs on one exchange). Each has an active toggle and an "auto-trade" toggle. |
| **History tab** | Log of detected opportunities (cross: buy/sell exchange and prices; circular: pairs and profit %). Tab badge shows unread count. |
| **Trades tab** | Log of executed auto-trades (success flag, message, order IDs, prices). Badge for unread results. |
| **Account tab** | Firebase email/password register/login/logout. Manage exchange API keys and the Hive wallet (account name + active key). Set the percentage threshold. |
| **Notifications** | Local notification when a new opportunity appears (edge-triggered, see §4). |

**Venues:** Binance, Bybit, Bitfinex (centralized, REST) and Hive Engine **DEX** (order book) and **Pools** (AMM liquidity pools), both on Hive.

**Pairs (hard-coded list, 18):** BTC/USDT, BTC/USDC, ETH/USDT, XRP, BNB, SOL, ADA, DOGE, TRX, MATIC vs USDT, ETH/BTC, BTC/USD, plus Hive-engine tokens (POB, WAX, BEE, SWAP.WAX) quoted in SWAP.HIVE / BEE.

## 2. Architecture

```
Crypto_ArbyApp (@main)
 └─ AppDelegate ── FirebaseApp.configure, notification permission, 30 s scan loop
      └─ ArbitrageOperation.execute()          (Operations/)
           ├─ refreshCrossOpportunities     for each active CrossArbitrageOpportunity
           └─ refreshCircularOpportunities  for each active CircularArbitrageOpportunity
                │  fetch   → Exchanges.mapper.getRequestHandler(exchange).getBidAskData(ticker)
                │  decide  → PriceComparator.compareCross/CircularPrices
                │  record  → DatabaseManager.save…History   (+ NotificationHandler)
                └  act     → CrossArbitrageExecutor / CircularArbitrageExecutor (if tradingActive)

UI (SwiftUI)  View ── ViewModel (ObservableObject) ── Model (struct)
  5 tabs: Prices | Opportunities | History | Trades | Account   (MainView, TabView)
  ViewModels read DatabaseManager and refresh when `DatabaseManager.changes` toggles;
  MainViewModel counts unread via NotificationCenter posts from DatabaseManager.
```

**Layers**

| Layer | Folder | Role |
|---|---|---|
| Constants | `Constants/` | `Exchanges` (per-venue `ExchangeParameters`: URLs, symbol format, endpoints, response type, request handler), `Cryptocurrencies` (pair list), `StringKeys`, `DefaultConfiguration` (scan interval 30 s, default pair BTCUSDT), `OrderType`, `TradeSide`. |
| Protocols | `Protocols/` | `RequestHandler` (static: `getBidAskData`, `submitTradeOrder`, `getBalance`; default implementation does the GET + decode), `PriceResponse` (Decodable → `BidAskData`). |
| Request handlers | `Common/Utils/RequestHandlers/` | One struct per venue. Sign requests (HMAC-SHA256 for Binance/Bybit, HMAC-SHA384 for Bitfinex via `CryptographyHandler`). Hive handlers POST JSON-RPC to Hive Engine and broadcast signed `custom_json` ops through `HiveTransactionBroadcaster`. |
| Data | `Common/Data/` | `BidAskData` (exchange, symbol, bid/ask price and quantity), `OrderData`, `TradeResponse`, per-venue Codable response structs. |
| Logic | `Common/Utils/PriceComparator.swift`, `Executors/` | Detection and execution (§4). |
| Persistence | `Persistence/` | Core Data (`DataModels`), `DatabaseManager` (CRUD facade), `KeychainManager` (secrets), `SettingsManager` (UserDefaults), `LoginManager` (Firebase Auth). |
| UI | `UI/Models`, `ViewModels`, `Views` | SwiftUI screens; one Model/ViewModel/View triple per screen. |

**Design patterns:** protocol-oriented request handlers with an exchange registry (`Exchanges.mapper`), singleton managers (`.shared`), MVVM, edge detection via a 2-element history array, Notification-based unread badges.

## 3. Database schema

Three stores:

### 3a. Core Data (`DataModels.xcdatamodel`, SQLite under the hood)

No relationships or foreign keys. Two abstract parents, four concrete children, two standalone watcher entities. Array attributes are `Transformable` (`NSSecureUnarchiveFromData`).

```
History (abstract)                      TradeHistory (abstract)
  timestamp: Date                         timestamp: Date
  ├─ CrossArbitrageHistory                message: String
  │    pairName, minExchange, maxExchange  success: Bool
  │    askPrice, bidPrice: Double          ├─ CrossArbitrageTradeHistory
  └─ CircularArbitrageHistory              │    symbol, askExchange, bidExchange
       exchange: String                    │    askOrderID, bidOrderID: String
       pairs: [String]                     │    askAmount, bidAmount, askPrice, bidPrice: Double
       profitPercentage: Double            └─ CircularArbitrageTradeHistory
                                                exchange: String
CrossArbitrageOpportunity                       orderIDs: [String]
  pairName: String                              pairs: [String]
  selectedExchanges: [String]                   prices: [Double]
  isActive: Bool
  tradingActive: Bool                  CircularArbitrageOpportunity
  history: [Bool]  (2 items)             exchangeName: String
                                         selectedPairs: [String]  (ordered trade chain)
                                         isActive, tradingActive: Bool
                                         history: [Bool]  (2 items)
```

| Entity | Purpose |
|---|---|
| `CrossArbitrageOpportunity` / `CircularArbitrageOpportunity` | A user's watcher. `isActive` = scanned; `tradingActive` = auto-trade on (switched **off** automatically after a failed trade). `history = [now, previous]` flags whether the condition was true at the last two scans. |
| `CrossArbitrageHistory` / `CircularArbitrageHistory` | One row per detected opportunity (a log of events, not of trades). |
| `CrossArbitrageTradeHistory` / `CircularArbitrageTradeHistory` | One row per auto-trade attempt, success or failure, with order IDs. |

### 3b. Keychain (generic passwords, keyed by `kSecAttrAccount`)
- Account = exchange name (`binance`, `bybit`, `bitfinex`) → JSON `{apiKey, apiSecret}`.
- Account = `hive` → JSON `{accountName, activeKey}` (`HiveWalletConfiguration`).

### 3c. UserDefaults (`SettingsManager`)
`monitoredCurrency` (default `BTCUSDT`), `percentageThreshold` (percent), `unreadNotifications`, `unreadTradeNotifications`.

## 4. Detection and execution logic

**Cross-exchange** (`compareCrossPrices`): take the lowest ask and highest bid across the selected exchanges. Opportunity if they're on different exchanges and `bid > ask × (1 + threshold)`. Fires only on the **rising edge** (`history[0] && !history[1]`), so one notification per episode. If `tradingActive`: `CrossArbitrageExecutor` sizes the trade as `min(askQty, bidQty, mainBalance, quoteBalance/askPrice)` and submits a market buy on one venue and a market sell on the other.

**Circular** (`compareCircularPrices`): start with 100 units of the first pair's quote currency, walk the chain of pairs (buy at ask when holding the quote, sell at bid when holding the base), tracking the executable size from top-of-book quantity. Opportunity if the chain returns to the start currency with `output > 100 × (1 + threshold)`. Same rising-edge rule. `CircularArbitrageExecutor` submits market orders step by step and stops on the first failed order, recording partial order IDs.

**Hive pools** have no order book, so bid/ask is synthesized from the pool price ±0.3%, and depth from a 0.7% price-deviation allowance.

**Scheduling:** `AppDelegate.scheduleScanner` re-arms a 30 s timer on a background queue. It only runs while the app process is alive. `BGTaskScheduler` code exists in `MainView` but is never called (and `handleAppRefresh` is empty), so there is no real background execution.

## 5. Safety posture as built
- Binance and Bybit **order** endpoints point at **testnets** (`testnet.binance.vision`, `api-testnet.bybit.com`) while **prices** come from mainnet. Bitfinex and Hive point at live endpoints.
- Secrets live in the Keychain; README says nothing leaves the device (Firebase is used only for app login).
- A failed trade turns that watcher's auto-trade off.

## 6. Things I noticed that look like bugs (not run, read only)

1. `PriceComparator.swift:14` — `max(by: {$0.bidPrice > $1.bidPrice})` returns the **lowest** bid, not the highest (inverted comparator).
2. `CrossArbitrageExecutor.swift:20` — the sell order is created with `side: .buy`; it should be `.sell`. The price field also uses `ask.bidPrice`.
3. `HiveDexRequestHandler.swift:22` — `sellBody` is built with `side: .buy`, so bid and ask come from the same side of the book.
4. `PriceComparator.swift:85–86` — circular threshold is divided by 100 twice, so a 0.5% setting acts like 0.005%. The cross path divides once.
5. `HivePoolsRequestHandler.swift:61` and `HiveDexRequestHandler.swift:72` — Hive account name `"bionicpainter"` is hard-coded for balance queries instead of using the stored wallet.
6. `GoogleService-Info.plist` is committed to the repo (Firebase config; the Firebase key is client-side but still worth rotating/restricting if the repo is public). `FirebaseFirestore` is in the Podfile but never imported.
7. `Cryptocurrencies.findPair` force-unwraps; an unknown symbol crashes the app. `DatabaseManager` fetches call `fatalError` on failure.
8. No fee, slippage or transfer-time model in either detector, and the cross executor sends both orders without checking that one succeeded before the other (leg risk).

## 7. How it relates to BasisArbitrager (this folder)

| | Crypto Arby (iOS) | BasisArbitrager (Python) |
|---|---|---|
| Venues | Binance, Bybit, Bitfinex, Hive DEX/pools | Jupiter (Solana) vs Bybit spot/perp |
| Detection | Top-of-book bid/ask vs a % threshold | Book-walked executable price at several USD sizes, **minus fees** |
| Scheduling | 30 s timer in the app | Backend collector, 10 s default, SQLite history |
| Storage | Core Data events + Keychain | SQLite `pairs → snapshots → quotes` (time series) |
| Trading | Auto-trade built in (testnet for Binance/Bybit) | Read-only, no order placement |
| Pair model | Fixed list of 18 | `pairs` table: add any Jupiter mint ↔ Bybit symbols |

Ideas from the app that BasisArbitrager could reuse: the rising-edge alert (notify once per episode), per-watcher auto-trade switch that disables itself after a failure, and the triangular-chain evaluator.
