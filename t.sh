
HOME=/tmp/t_son
reportar(){ echo "   [reportar] $*"; }
eval "$(sed -n '/^_sonando_guardar()/,/^}/p' /workspace/project/46f8fa06c9da45968718351458471c11/termux_musica2.sh)"
_sonando_guardar "P_Qw4KgqpYI" 'The Thrill Is Gone - B.B. King'
echo "--- archivo ---"; cat "$HOME/.vera_sonando.json"
