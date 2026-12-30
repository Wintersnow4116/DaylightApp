import DaylightCore
import SwiftUI

struct DaylightProgressView: View {
    @ObservedObject var store: DaylightStore
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        Group {
            if store.isLoaded {
                TabView {
                    TodayView(store: store)
                        .tabItem {
                            Label("今日", systemImage: "sun.max")
                                .accessibilityIdentifier("tab.today")
                        }
                    DaylightHistoryView(store: store)
                        .tabItem {
                            Label("历史", systemImage: "calendar")
                                .accessibilityIdentifier("tab.history")
                        }
                    DaylightSettingsView(store: store)
                        .tabItem {
                            Label("设置", systemImage: "gearshape")
                                .accessibilityIdentifier("tab.settings")
                        }
                }
            } else {
                VStack(spacing: 20) {
                    Text("日光习惯").font(.title)
                    if store.isBusy {
                        ProgressView("正在恢复记录")
                    } else {
                        Text("尚未载入记录。读取失败时不会覆盖原文件。")
                        Button("重新读取") { Task { await store.load() } }
                    }
                }
                .padding()
            }
        }
        .modifier(DaylightNavigationAppearance())
        .task { await store.load() }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active { store.refreshClock() }
        }
        .alert("操作未完成", isPresented: Binding(
            get: { store.errorMessage != nil },
            set: { if !$0 { store.errorMessage = nil } }
        )) {
            Button("知道了", role: .cancel) { store.errorMessage = nil }
        } message: {
            Text(store.errorMessage ?? "")
        }
    }
}
