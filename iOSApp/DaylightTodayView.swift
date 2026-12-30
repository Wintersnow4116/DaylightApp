import DaylightCore
import SwiftUI

struct TodayView: View {
    @ObservedObject var store: DaylightStore
    @Environment(\.colorScheme) private var scheme
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    private var palette: DaylightPalette { DaylightPalette(scheme: scheme) }

    var body: some View {
        NavigationStack {
            TimelineView(.periodic(from: store.referenceDate, by: 1)) { _ in
                today(at: Date())
            }
            .navigationTitle("今日户外活动")
            .navigationBarTitleDisplayMode(.inline)
            .toolbarBackground(.hidden, for: .navigationBar)
            .accessibilityIdentifier("screen.today")
        }
    }

    private func today(at now: Date) -> some View {
        let calendar = Calendar.current
        var sessions = store.journal.sessions
        if let active = store.journal.activeSession,
           let provisional = try? active.finished(at: now) {
            sessions.append(provisional)
        }
        let summary = try? DailyDaylightSummary(
            dayContaining: now, sessions: sessions,
            goalMinutes: store.journal.goalMinutes, calendar: calendar
        )
        return ScrollView {
            VStack(alignment: .leading, spacing: DaylightStyle.Space.medium) {
                header(at: now)
                if let summary {
                    progressCard(summary)
                } else {
                    DaylightCard {
                        Text("当前日历无法计算今日汇总，请检查系统日期设置。")
                    }
                }
                recordingCard(at: now)
                guidanceCard(summary)
                Text("日光时间代表你主动记录的户外活动时间，不是传感器测量的真实日光暴露，也不会排除夜间记录。")
                    .font(.footnote)
                    .foregroundStyle(palette.secondaryInk)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .frame(maxWidth: 560)
            .padding(DaylightStyle.Space.medium)
            .frame(maxWidth: .infinity)
        }
        .background { DaylightSkyBackground() }
        .foregroundStyle(palette.ink)
    }

    private func header(at now: Date) -> some View {
        VStack(alignment: .leading, spacing: DaylightStyle.Space.small) {
            Label {
                Text(now, format: .dateTime.month().day().weekday(.wide))
                    .foregroundStyle(palette.secondaryInk)
            } icon: {
                Image(systemName: "sun.max.fill").foregroundStyle(palette.gold)
                    .accessibilityHidden(true)
            }
            .font(.subheadline.weight(.medium))
            Text("留一点时间，感受户外")
                .font(.title2.weight(.medium))
                .accessibilityAddTraits(.isHeader)
        }
        .padding(.vertical, DaylightStyle.Space.small)
    }

    private func progressCard(_ summary: DailyDaylightSummary) -> some View {
        DaylightCard(isHero: true) {
            VStack(spacing: DaylightStyle.Space.medium) {
                Text("日光时间")
                    .font(DaylightStyle.headingFont)
                    .accessibilityAddTraits(.isHeader)
                if dynamicTypeSize.isAccessibilitySize {
                    DaylightSolarRing(progress: summary.completionRatio)
                        .aspectRatio(1, contentMode: .fit)
                        .frame(maxWidth: 208)
                    duration(summary)
                } else {
                    ZStack {
                        DaylightSolarRing(progress: summary.completionRatio)
                        duration(summary).padding(36)
                    }
                    .frame(maxWidth: 240)
                    .frame(height: 208)
                }
                Text("每日目标：\(summary.progress.goalMinutes) 分钟")
                    .font(.subheadline)
                    .foregroundStyle(palette.secondaryInk)
                    .accessibilityIdentifier("today.goal")
                    .accessibilityValue(String(summary.progress.goalMinutes))
                Text(summary.remainingMinutes == 0
                     ? "今日目标已完成"
                     : "还需 \(summary.remainingMinutes) 分钟（按完整分钟计算）")
                    .font(.footnote)
                    .foregroundStyle(palette.secondaryInk)
                if store.journal.activeSession != nil {
                    Text("今日累计包含正在记录的时间；结束后保存为完整记录。")
                        .font(.footnote)
                        .foregroundStyle(palette.secondaryInk)
                }
            }
            .multilineTextAlignment(.center)
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity)
        }
    }

    private func duration(_ summary: DailyDaylightSummary) -> some View {
        VStack(spacing: 4) {
            Text(summary.progress.outdoorMinutes.formatted())
                .font(DaylightStyle.metricFont)
                .monospacedDigit()
            Text("分钟").font(.subheadline).foregroundStyle(palette.secondaryInk)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("今日累计 \(DaylightFormatting.duration(summary.totalDuration))")
        .accessibilityValue("今日目标进度，百分之 \(Int(summary.completionRatio * 100))")
    }

    private func recordingCard(at now: Date) -> some View {
        DaylightCard {
            VStack(alignment: .leading, spacing: DaylightStyle.Space.medium) {
                if let active = store.journal.activeSession {
                    Text("本次计时").font(.headline)
                        .accessibilityIdentifier("today.activeSession.\(active.id.uuidString)")
                    Text(DaylightFormatting.duration(active.elapsed(at: now)))
                        .font(.title2).monospacedDigit()
                        .accessibilityIdentifier("today.elapsedSeconds")
                        .accessibilityLabel("本次计时（秒）")
                        .accessibilityValue(String(Int(active.elapsed(at: now))))
                    Text("开始于 \(active.start.formatted(date: .abbreviated, time: .standard))")
                        .font(.footnote)
                        .foregroundStyle(palette.secondaryInk)
                        .accessibilityIdentifier("today.sessionStart")
                    if now < active.start {
                        Text("系统时间早于开始时间。请校正时间后结束记录；已保存的开始时间保持不变。")
                            .foregroundStyle(.red)
                    }
                    Button("结束并保存", role: .destructive) {
                        Task { await store.finish() }
                    }
                    .buttonStyle(DaylightActionStyle())
                    .accessibilityIdentifier("today.endSession")
                    .disabled(store.isBusy)
                } else {
                    Text("记录户外活动").font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    Button { Task { await store.start() } } label: {
                        Label("开始户外活动", systemImage: "play.fill")
                    }
                    .buttonStyle(DaylightActionStyle())
                    .accessibilityIdentifier("today.startSession")
                    .disabled(store.isBusy)
                }
                if store.isBusy { ProgressView("正在保存") }
            }
        }
    }

    private func guidanceCard(_ summary: DailyDaylightSummary?) -> some View {
        DaylightCard {
            VStack(alignment: .leading, spacing: DaylightStyle.Space.small) {
                Label("户外提醒", systemImage: "leaf")
                    .font(.headline)
                    .accessibilityAddTraits(.isHeader)
                Text(store.journal.activeSession != nil
                     ? "记录正在进行。若环境不适合继续停留，可以随时结束并保存。"
                     : summary?.remainingMinutes == 0
                     ? "今天已达到设定的记录目标，无需为增加时长而继续停留户外。"
                     : "按自己的节奏安排户外活动，无需为了完成目标而延长暴露。")
                Text("暂无实时紫外线或天气数据。外出前请查看当地预报，做好防晒；条件不利时优先防护或留在室内。")
                    .foregroundStyle(palette.secondaryInk)
            }
            .font(.subheadline)
            .fixedSize(horizontal: false, vertical: true)
        }
    }
}
