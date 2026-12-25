---
name: emil-apple-design
description: Fluid, physical motion and gestures for native iOS and iPadOS apps in SwiftUI and UIKit, based on Apple's WWDC design talks. Use when building, fixing, or reviewing a custom drag, swipe, fling, or hold gesture, a spring or interruptible animation, haptics, or Reduce Motion behavior, or when a gesture lags behind the finger, jumps on release, or can't be caught mid-animation. Also helps decide whether something should animate at all. Not needed for a plain system sheet, tab bar, or navigation push. For HIG rules use apple-design.
---

# Fluid Motion for iOS

## Initial Response

If the user runs this skill on its own, with no request attached, reply only with:

> I'm ready to help you build fluid motion and gestures for iOS and iPadOS, based on Apple's WWDC design talks.

Otherwise, start on the request.

This knowledge comes from Apple's WWDC design talks, chiefly *Designing Fluid Interfaces* (WWDC 2018), mapped to SwiftUI and UIKit.

The through-line: **an interface feels alive when motion starts from the current on-screen value, inherits the finger's velocity, projects momentum forward, and can be grabbed and reversed at any instant.** Springs make this natural, because they are interruptible and velocity-aware.

## 1. System components first

System sheets, tab bars, navigation stacks, scroll views, lists, menus, and toggles already do everything below, and they follow the user's accessibility settings and each new OS. **Use the system component first. Build a custom gesture or transition only when no system component covers the interaction**, and say which one you ruled out.

| You want | Use |
| --- | --- |
| Bottom sheet, drawer, resizable panel | `.sheet` + `.presentationDetents([.medium, .large])`, `.presentationDragIndicator(.visible)`; UIKit `UISheetPresentationController` |
| Block swipe-to-dismiss while there are unsaved changes | `.interactiveDismissDisabled(_:)` |
| Tab bar, navigation, swipe back | `TabView`, `NavigationStack` |
| Row actions, reordering, pull to refresh | `.swipeActions`, `.onMove`, `.refreshable` |
| Paging, snapping carousels | `ScrollView` + `.scrollTargetBehavior(.paging)` or `.viewAligned` |
| An element that grows into another | `.matchedGeometryEffect`; iOS 18 `.navigationTransition(.zoom(sourceID:in:))` |
| Bar and sheet materials, scroll edge effects | the system's own; leave bar backgrounds alone |

Don't rebuild a system sheet to change its curve, and don't draw your own translucent bar. `toolbars › Best practices` in the HIG asks you to reduce custom toolbar backgrounds because they interfere with the system's effects.

## 2. Should it move at all?

Ask how often a person will see it.

| Frequency | Decision |
| --- | --- |
| 100+ times a day (keyboard shortcuts, typing, key bars) | No animation |
| Tens of times a day (list navigation, toggling a panel) | Remove it, or keep only what the system adds |
| Occasional (sheets, banners) | Standard animation |
| Rare or first-time (onboarding, completing something) | Room for delight |

**Don't animate actions started from the keyboard.** Every animation needs an answer to "why does this move?": it shows where something came from, shows a state change, confirms input, or prevents a jarring jump. "It looks nice" on a frequent action isn't one. The HIG agrees: "generally avoid adding motion to UI interactions that occur frequently" (`motion › Best practices`).

## 3. Response

- **Give feedback on touch-down, not on release.** System buttons do. A custom `ButtonStyle` reads `configuration.isPressed`; any visible change works (color, opacity, a slight scale), so follow the app's existing one.
- **Audit every delay on the input path**: debounces, timers, waiting for a transition, a double-tap recognizer that holds back single taps.
- **Feedback is continuous during the interaction**, not only at its end.

## 4. The two phases of a gesture

> "Touch and content should move together."

**Finger down: track 1:1.** Position maps directly to the finger, with no spring, easing, or duration, and it respects the offset from where the person grabbed. Resist past a boundary (rubber-band) instead of stopping dead.

**Finger up: a spring finishes the motion.** It starts from the on-screen position at the finger's release velocity, and heads for where the gesture was *going*, not the nearest edge.

- **Decide from the projected end point**, which covers both a long slow drag and a short fast flick. SwiftUI gives you `predictedEndTranslation`; in UIKit, project the velocity as below.
- **Bounce only when the gesture carried momentum.** A panel that was flicked may overshoot slightly; the same panel closed by a button doesn't.
- **Snap back quickly** when the gesture didn't pass the threshold.
- **Derive linked values from the same progress.** A dimming layer or a scaling background is computed from the drag offset, never animated separately, or the two drift apart when the gesture is interrupted.
- **Hold-to-confirm is asymmetric**: linear progress while holding, quick return on release.

### SwiftUI

```swift
struct DraggableCard: View {
  let travel: CGFloat
  let onDismiss: () -> Void
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  @State private var offset: CGFloat = 0

  var body: some View {
    RoundedRectangle(cornerRadius: 16)
      .offset(y: offset)
      .gesture(drag)
  }

  private var drag: some Gesture {
    DragGesture(minimumDistance: 10, coordinateSpace: .global)
      .onChanged { value in
        var transaction = Transaction()
        transaction.tracksVelocity = true  // the release spring picks this up
        withTransaction(transaction) {
          let y = value.translation.height
          offset = y >= 0 ? y : rubberBand(y, limit: travel)
        }
      }
      .onEnded { value in
        let dismisses = value.predictedEndTranslation.height > travel / 2
        let animation: Animation = reduceMotion
          ? .easeOut(duration: 0.2)
          : .spring(response: 0.3, dampingFraction: dismisses ? 1 : 0.8)
        withAnimation(animation) {
          offset = dismisses ? travel : 0
        } completion: {
          if dismisses { onDismiss() }
        }
      }
  }
}

func rubberBand(_ overshoot: CGFloat, limit: CGFloat, constant: CGFloat = 0.55) -> CGFloat {
  overshoot * limit * constant / (limit + constant * abs(overshoot))
}
```

`@State` holds the *target*, not the on-screen value, so grabbing this card while it is still settling makes it jump. When it must be catchable mid-flight, use the UIKit version (wrap it in `UIViewRepresentable`), or animate the drag updates with `.interactiveSpring` so they blend from the current position.

### UIKit, catchable mid-flight

```swift
@MainActor
final class PanelDragger: NSObject {
  private let panel: UIView
  private let travel: CGFloat
  private var animator: UIViewPropertyAnimator?
  private var startY: CGFloat = 0

  init(panel: UIView, travel: CGFloat) {
    self.panel = panel
    self.travel = travel
    super.init()
    panel.addGestureRecognizer(
      UIPanGestureRecognizer(target: self, action: #selector(handlePan)))
  }

  @objc private func handlePan(_ pan: UIPanGestureRecognizer) {
    switch pan.state {
    case .began:
      animator?.stopAnimation(true)  // leaves the panel where it is on screen
      startY = panel.transform.ty
    case .changed:
      panel.transform.ty = startY + pan.translation(in: panel.superview).y
    case .ended, .cancelled:
      settle(velocity: pan.velocity(in: panel.superview).y)
    default:
      break
    }
  }

  private func settle(velocity: CGFloat) {
    let current = panel.transform.ty
    let rate = UIScrollView.DecelerationRate.normal.rawValue
    let projected = current + velocity / 1000 * rate / (1 - rate)
    let target = projected > travel / 2 ? travel : 0
    let distance = target - current
    let relative = abs(distance) < 1 ? 0 : velocity / distance  // fraction of the distance per second
    let timing = UISpringTimingParameters(
      dampingRatio: 0.8, initialVelocity: CGVector(dx: 0, dy: relative))
    let animator = UIViewPropertyAnimator(duration: 0.4, timingParameters: timing)
    animator.addAnimations { self.panel.transform.ty = target }
    animator.startAnimation()
    self.animator = animator
  }
}
```

Keep a strong reference to the dragger; the recognizer doesn't retain its target. A panel that moves while Reduce Motion is on should settle without overshoot: check `UIAccessibility.isReduceMotionEnabled` and use `dampingRatio: 1`.

## 5. Interruptibility

> "The thought and the gesture happen in parallel."

- **Never lock out input during a transition.** No `isUserInteractionEnabled = false` and no `.disabled` just because something is moving.
- **Start from the on-screen value**, never the target. Starting from the target causes a visible jump.
- **Blend velocity on reversal.** A new SwiftUI spring that retargets a running one keeps its velocity. Fixed-duration curves (`.easeInOut(duration:)`) don't, so avoid them on anything a finger can touch.
- **Animate X and Y separately** when they have different velocities.

## 6. Springs

Think in two parameters. **Damping ratio** controls overshoot: `1.0` settles with none, lower is bouncier. **Response** is how quickly it reaches the target, in seconds; it isn't a duration.

| Interaction | Damping | Response |
| --- | --- | --- |
| Default UI motion | `1.0` | `0.3`–`0.4` |
| Move or reposition | `1.0` | `0.4` |
| Rotation | `0.8` | `0.4` |
| Drawer, or a flick with momentum | `0.8` | `0.3` |

| Need | SwiftUI | UIKit |
| --- | --- | --- |
| Explicit spring | `.spring(response:dampingFraction:)` or `.spring(duration:bounce:)` | `UISpringTimingParameters(duration:bounce:initialVelocity:)` |
| No bounce, small, playful | `.smooth`, `.snappy`, `.bouncy` | the same initializer with `bounce` 0, 0.15, 0.3 |
| Follow a finger with blending | `.interactiveSpring(response:dampingFraction:)` | set the property directly |
| Pause, scrub, reverse | gesture-driven state | `UIViewPropertyAnimator`: `pauseAnimation()`, `fractionComplete`, `isReversed` |
| Know when it settled | `withAnimation(_:_:completion:)` | `addCompletion(_:)` |

## 7. Gesture details

- **Tap**: highlight on touch-down, commit on touch-up, allow cancelling by dragging away. Hit region at least 44 by 44 pt; grow it with `.contentShape` and padding, not a bigger drawing.
- **Drag**: a small threshold (about 10 pt) before committing to a direction, then track.
- **Prefer continuous recognizers** (`DragGesture`, `UIPanGestureRecognizer`) over ones that only report a final swipe.
- **Coexist with scrolling and system edges.** Resolve conflicts with `.simultaneousGesture`, `.highPriorityGesture`, or the recognizer delegate, and don't take over swipe-back or the Home indicator area.
- **A gesture is never the only way** to do something important; offer a button or menu too.

## 8. Spatial consistency

> "If something disappears one way, we expect it to emerge from where it came."

- **Enter and leave along the same path**: `.transition(.move(edge: .bottom))` in both directions. Something that came from the bottom is dismissed by swiping down.
- **Grow from the source.** Anchor a custom popup to its trigger with `.scaleEffect(_:anchor:)`, starting near full size (about 0.95) with opacity, never from zero. System menus and popovers already do.
- **Intermediate frames point at the outcome**, so a person can predict where the motion ends.

## 9. Haptics and sound

1. **Causality**: fire on the event that caused it, such as the item snapping home.
2. **Harmony**: visual, sound, and haptic land together.
3. **Utility**: only for meaningful moments. Constant feedback trains people to ignore all of it.

SwiftUI: `.sensoryFeedback(.success, trigger:)`. UIKit: `UIImpactFeedbackGenerator` and its siblings. Standard controls already play their own; don't double them.

## 10. Reduced motion, transparency, contrast

Reduced motion means a gentler equivalent, not no feedback.

| Setting | SwiftUI | UIKit | Response |
| --- | --- | --- | --- |
| Reduce Motion | `accessibilityReduceMotion` | `UIAccessibility.isReduceMotionEnabled` | Cross-fade instead of sliding or scaling; no overshoot. Direct finger tracking stays, because the person makes that motion |
| Reduce Transparency | `accessibilityReduceTransparency` | `UIAccessibility.isReduceTransparencyEnabled` | Opaque background behind any custom material |
| Increase Contrast | `colorSchemeContrast` | `UIAccessibility.isDarkerSystemColorsEnabled` | Stronger borders and fills |

System components respond by themselves; this is for what you draw. Also avoid large moving backgrounds, slow endless oscillation, and abrupt brightness jumps.

## 11. Materials and type

Leave both to the system unless the design has a stated reason.

- **Materials**: system bars and sheets bring their own. In content, `.background(.regularMaterial)` can separate an element from what is behind it. Don't stack light translucent surfaces on each other. For the rules, use the `apple-design` skill.
- **Type**: text styles (`.body`, `.headline`) carry size, leading, and tracking, and scale with Dynamic Type. For a custom font use `.custom(_:size:relativeTo:)`, and scale spacing with `@ScaledMetric`. Build hierarchy from weight, size, and leading together.

## 12. Performance and process

- A gesture that stutters is doing too much per update. Keep the state that changes on every frame in the smallest view that needs it, and animate `offset`, `scaleEffect`, `opacity`, or `transform` rather than layout.
- Measure with Instruments (Animation Hitches) on a device before optimizing.
- **Check the feel on a real device.** The simulator shows neither touch latency nor haptics, and a compiled example isn't a verified feel. Record the screen and step through frames to name what looks wrong.
- Prototype interactively, and design motion together with the visuals.

## Review checklist

| Check | Expected |
| --- | --- |
| Is there a system component for this? | Used, or the reason it doesn't fit is stated |
| How often is it seen? | Frequent actions have no added motion |
| Finger down | 1:1 from the grab point, resistance at the edge |
| Finger up | Spring with the release velocity, target from the projected end |
| Grabbed mid-animation | Continues from where it is on screen |
| Direction | Leaves the way it came |
| Reduce Motion on | Cross-fade or a settle without overshoot |
| Hit region | At least 44 by 44 pt |
