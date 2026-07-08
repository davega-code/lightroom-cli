import typer

app = typer.Typer(help="Interact with your Adobe Lightroom library.", no_args_is_help=True)
auth_app = typer.Typer(help="Authentication commands.", no_args_is_help=True)
app.add_typer(auth_app, name="auth")
