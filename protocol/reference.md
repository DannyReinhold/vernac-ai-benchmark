# Vernac 1.0.0 quick reference

A file starts with `namespace example.domain;`. A value object may have named
components, such as `value Quantity(int units)`. In a native validation, read a
component with a message, such as `self units`. A `require` ends in a period, and
a value declaration ends in a semicolon. Use `&&`, `||` and `!` for boolean
operators. Keep a compound condition inside the guard parentheses.

```vernac
namespace demo.stock;
value ReorderPoint(int units) validates {
    require ((self units >= 2) && (self units <= 60)) else PointOutsideRange.
};
```

An aggregate declares its identity in square brackets. The compiler provides its
ID. Mutable fields use `mut`. A native modifying body uses `vernac`, message
syntax for reads, and a period after an assignment.

```vernac
namespace demo.switches;
id SwitchId;
value SwitchState = OFF | ON;
aggregate Switch[SwitchId](mut SwitchState state) behavior {
    modify void turnOn() vernac {
        require (self state == SwitchState OFF) else AlreadyOn.
        self state = SwitchState ON.
    }
} list Switches;
```

A scenario constructs data with positional arguments, calls modifying behaviors
with `when`, and can inspect fields or check rejection.

```vernac
namespace demo.switches;
suite SwitchRules {
    scenario turnsOnOnce {
        given device = Switch(SwitchState.OFF);
        when device.turnOn();
        expect device.state equals SwitchState.ON;
        when device.turnOn() rejects AlreadyOn;
    }
}
```
