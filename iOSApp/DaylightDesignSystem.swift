import SwiftUI

/// Presentation tokens only. Solar gold is independent of semantic risk colors.
enum DaylightStyle {
    enum Space {
        static let small: CGFloat = 8
        static let medium: CGFloat = 16
        static let large: CGFloat = 24
    }

    static let cardRadius: CGFloat = 28
    static let controlRadius: CGFloat = 18
    static let metricFont: Font = .system(.largeTitle, design: .rounded, weight: .semibold)
    static let headingFont: Font = .title3.weight(.medium)
}

struct DaylightPalette {
    let scheme: ColorScheme

    private var dark: Bool { scheme == .dark }
    var background: Color { dark ? Color(red: 0.07, green: 0.11, blue: 0.17) : Color(red: 0.97, green: 0.96, blue: 0.93) }
    var surface: Color { dark ? Color(red: 0.11, green: 0.16, blue: 0.22) : Color(red: 0.99, green: 0.98, blue: 0.95) }
    var sky: Color { dark ? Color(red: 0.10, green: 0.20, blue: 0.32) : Color(red: 0.81, green: 0.91, blue: 0.97) }
    var ink: Color { dark ? Color(red: 0.93, green: 0.95, blue: 0.97) : Color(red: 0.14, green: 0.20, blue: 0.26) }
    var secondaryInk: Color { dark ? Color(red: 0.72, green: 0.78, blue: 0.84) : Color(red: 0.34, green: 0.39, blue: 0.43) }
    var gold: Color { dark ? Color(red: 0.94, green: 0.76, blue: 0.43) : Color(red: 0.59, green: 0.39, blue: 0.07) }
    var sunlight: Color { Color(red: 0.94, green: 0.75, blue: 0.36) }
    var actionInk: Color { Color(red: 0.14, green: 0.20, blue: 0.26) }
    var track: Color { ink.opacity(dark ? 0.20 : 0.13) }
}

struct DaylightSkyBackground: View {
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        let palette = DaylightPalette(scheme: scheme)
        GeometryReader { geometry in
            ZStack(alignment: .topTrailing) {
                palette.background
                LinearGradient(
                    colors: [palette.sky, palette.sky.opacity(0.45), palette.background.opacity(0)],
                    startPoint: .top, endPoint: .bottom
                )
                .frame(height: min(geometry.size.height, 520))
                RadialGradient(
                    colors: [palette.sunlight.opacity(scheme == .dark ? 0.12 : 0.20), .clear],
                    center: .center, startRadius: 0, endRadius: 150
                )
                .frame(width: 300, height: 300)
                .offset(x: 70, y: -80)
            }
        }
        .ignoresSafeArea()
        .accessibilityHidden(true)
    }
}

struct DaylightCard<Content: View>: View {
    @Environment(\.colorScheme) private var scheme
    @Environment(\.accessibilityContrast) private var contrast
    var isHero = false
    let content: Content

    init(isHero: Bool = false, @ViewBuilder content: () -> Content) {
        self.isHero = isHero
        self.content = content()
    }

    var body: some View {
        let palette = DaylightPalette(scheme: scheme)
        content
            .padding(DaylightStyle.Space.large)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background {
                RoundedRectangle(cornerRadius: DaylightStyle.cardRadius, style: .continuous)
                    .fill(palette.surface)
                    .overlay {
                        if isHero {
                            RoundedRectangle(cornerRadius: DaylightStyle.cardRadius, style: .continuous)
                                .fill(LinearGradient(colors: [palette.sky.opacity(0.40), .clear], startPoint: .topLeading, endPoint: .bottomTrailing))
                        }
                    }
                    .overlay {
                        RoundedRectangle(cornerRadius: DaylightStyle.cardRadius, style: .continuous)
                            .strokeBorder(palette.ink.opacity(contrast == .increased ? 0.38 : 0.06), lineWidth: 1)
                    }
            }
    }
}

/// A decorative, bounded solar arc. The caller supplies the accessible metric.
struct DaylightSolarRing: View {
    let progress: Double
    @Environment(\.colorScheme) private var scheme
    @Environment(\.accessibilityReduceTransparency) private var reduceTransparency
    @Environment(\.accessibilityContrast) private var contrast

    private var fraction: Double { progress.isFinite ? min(1, max(0, progress)) : 0 }

    var body: some View {
        let palette = DaylightPalette(scheme: scheme)
        GeometryReader { geometry in
            let diameter = min(geometry.size.width, geometry.size.height)
            let radius = max(0, diameter / 2 - 15)
            let angle = fraction * 2 * Double.pi - Double.pi / 2
            ZStack {
                Circle().stroke(contrast == .increased ? palette.secondaryInk : palette.track, lineWidth: 3)
                Circle().trim(from: 0, to: fraction)
                    .stroke(palette.gold, style: StrokeStyle(lineWidth: 3, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                ZStack {
                    if !reduceTransparency {
                        Circle().fill(RadialGradient(colors: [palette.sunlight.opacity(0.35), .clear], center: .center, startRadius: 1, endRadius: 14))
                            .frame(width: 28, height: 28)
                    }
                    Circle().fill(palette.sunlight).frame(width: 9, height: 9)
                    Circle().strokeBorder(palette.gold, lineWidth: 1.5).frame(width: 9, height: 9)
                }
                .offset(x: radius * CGFloat(cos(angle)), y: radius * CGFloat(sin(angle)))
            }
            .frame(width: radius * 2, height: radius * 2)
            .frame(width: geometry.size.width, height: geometry.size.height)
        }
        .accessibilityHidden(true)
    }
}

struct DaylightActionStyle: ButtonStyle {
    @Environment(\.colorScheme) private var scheme
    @Environment(\.isEnabled) private var enabled

    func makeBody(configuration: Configuration) -> some View {
        let palette = DaylightPalette(scheme: scheme)
        configuration.label
            .font(.body.weight(.medium))
            .frame(maxWidth: .infinity, minHeight: 48)
            .padding(.horizontal, DaylightStyle.Space.medium)
            .padding(.vertical, DaylightStyle.Space.small)
            .foregroundStyle(palette.actionInk)
            .background(palette.sunlight.opacity(enabled ? (configuration.isPressed ? 0.65 : 1) : 0.30), in: RoundedRectangle(cornerRadius: DaylightStyle.controlRadius, style: .continuous))
    }
}

/// Leave tab layout, focus, materials, and safe areas to the native TabView.
struct DaylightNavigationAppearance: ViewModifier {
    @Environment(\.colorScheme) private var scheme

    func body(content: Content) -> some View {
        content.tint(DaylightPalette(scheme: scheme).gold)
    }
}
