**Breaking:** a class inheriting a `Factories` from several bases fails with a
`TypeError` unless the first of them holds the classes of the others: the
order of the bases dropped theirs silently, a policy of a change included.
Declare the slot from the classes of all: `Factories[...](*First.checks.classes,
*Second.checks.classes)`.
