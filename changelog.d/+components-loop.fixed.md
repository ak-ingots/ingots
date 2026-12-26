Components waiting for each other fail with the `RuntimeError` naming the loop
when several of them are awaited at once, `components run-forever`: they hung.
A task a component starts while it configures no longer fails with that error
when it awaits this component, configured since.
