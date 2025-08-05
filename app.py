from flask import Flask, render_template, redirect, url_for, request, session, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'SEGREDO_SUPERSEGURO'  # Mantenha esta chave secreta e segura!
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///gincana.db'
db = SQLAlchemy(app)


@app.context_processor
def inject_datetime():
    """Injeta o objeto datetime em todos os templates."""
    return {'datetime': datetime}


# Tabela de associação para a relação muitos-para-muitos entre Professor e Turma
professor_turma_association = db.Table('professor_turma_association',
                                       db.Column('professor_id', db.Integer, db.ForeignKey('usuario.id'),
                                                 primary_key=True),
                                       db.Column('turma_id', db.Integer, db.ForeignKey('turma.id'), primary_key=True)
                                       )


# MODELOS
class Usuario(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    login = db.Column(db.String(50), unique=True, nullable=False)
    senha_hash = db.Column(db.String(200), nullable=False)
    tipo = db.Column(db.String(20), nullable=False)  # 'moderador', 'coordenador', 'professor'
    aprovado = db.Column(db.Boolean, default=False)

    # Relação com Turmas (apenas para professores)
    # lazy='dynamic' no backref significa que turma.professores_associados é um query object
    # A relação turmas_associadas por padrão é lazy='select' ou True, retornando uma InstrumentedList
    turmas_associadas = db.relationship(
        'Turma',
        secondary=professor_turma_association,
        backref=db.backref('professores_associados', lazy='dynamic')
    )


class Turma(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(50), nullable=False)


class Prova(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    tipo = db.Column(db.String(50), nullable=False)
    pontuacao = db.Column(db.Integer, nullable=False)
    configuracoes = db.Column(db.Text, nullable=True)


class Pontuacao(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    turma_id = db.Column(db.Integer, db.ForeignKey('turma.id'))
    prova_id = db.Column(db.Integer, db.ForeignKey('prova.id'))
    item = db.Column(db.String(100))
    pontos = db.Column(db.Integer)
    multiplicador = db.Column(db.Integer)
    professor_id = db.Column(db.Integer, db.ForeignKey('usuario.id'))
    data = db.Column(db.DateTime, default=datetime.utcnow)

    # Adicionar relacionamentos para facilitar o acesso aos dados relacionados
    turma = db.relationship('Turma', backref='pontuacoes_da_turma')
    prova = db.relationship('Prova', backref='pontuacoes_da_prova')
    professor = db.relationship('Usuario', backref='pontuacoes_lancadas')


# ROTAS INICIAIS
@app.route('/')
def index():
    """Renderiza a página inicial."""
    return render_template('index.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    """Lida com o login de usuários e moderadores."""
    if request.method == 'POST':
        login_user = request.form['login']
        senha = request.form['senha']

        # Login do moderador (hardcoded para exemplo)
        if login_user == 'SAVIO' and senha == 'Ws396525$':
            session['usuario_id'] = 'moderador'
            session['tipo'] = 'moderador'  # Adiciona o tipo para o moderador
            flash('Login de moderador realizado com sucesso!', 'success')
            return redirect(url_for('painel_moderador'))

        # Login de usuários comuns
        user = Usuario.query.filter_by(login=login_user).first()
        if user and check_password_hash(user.senha_hash, senha):
            if not user.aprovado:
                flash('Sua conta está aguardando aprovação da moderação.', 'warning')
                return redirect(url_for('login'))

            session['usuario_id'] = user.id
            session['tipo'] = user.tipo
            flash(f'Bem-vindo, {user.nome}!', 'success')

            if user.tipo == 'coordenador':
                return redirect(url_for('painel_coordenador'))
            else:  # Professor
                return redirect(url_for('painel_professor'))

        flash('Login inválido. Verifique suas credenciais.', 'error')
    return render_template('login.html')


@app.route('/cadastro', methods=['GET', 'POST'])
def cadastro():
    """Lida com o cadastro de novos usuários."""
    if request.method == 'POST':
        nome = request.form['nome']
        login = request.form['login']
        senha = request.form['senha']
        tipo = request.form['tipo']

        # Verifica se o login já existe
        if Usuario.query.filter_by(login=login).first():
            flash('Este login já está em uso. Por favor, escolha outro.', 'error')
            return render_template('cadastro.html', nome=nome, login=login, tipo=tipo)

        senha_hash = generate_password_hash(senha)
        user = Usuario(nome=nome, login=login, senha_hash=senha_hash, tipo=tipo,
                       aprovado=False)  # Sempre inicia como não aprovado
        db.session.add(user)
        db.session.commit()
        flash('Cadastro enviado para aprovação. Aguarde a liberação da moderação.', 'info')
        return redirect(url_for('login'))
    return render_template('cadastro.html')


@app.route('/painel/moderador')
def painel_moderador():
    """Exibe o painel do moderador."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado. Você não tem permissão para acessar esta página.', 'error')
        return redirect(url_for('login'))
    return render_template('painel_moderador.html')


@app.route('/excluir_usuario/<int:usuario_id>')
def excluir_usuario(usuario_id):
    """Exclui um usuário (apenas se for moderador)."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    user = Usuario.query.get_or_404(usuario_id)
    # Antes de excluir o usuário, remova associações se houver
    if user.tipo == 'professor':
        user.turmas_associadas.clear()  # Desassocia o professor de todas as turmas

    db.session.delete(user)
    db.session.commit()
    flash(f'Usuário {user.nome} excluído com sucesso!', 'success')
    return redirect(url_for('visualizar_usuarios'))


@app.route('/painel/coordenador')
def painel_coordenador():
    """Exibe o painel do coordenador."""
    if 'usuario_id' not in session or session.get('tipo') != 'coordenador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))
    return render_template('painel_coordenador.html')


@app.route('/painel/professor')
def painel_professor():
    """Exibe o painel do professor, mostrando suas turmas e pontuações."""
    if 'usuario_id' not in session or session.get('tipo') != 'professor':
        flash('Acesso negado. Você não tem permissão para acessar esta página.', 'error')
        return redirect(url_for('login'))

    professor_id = session['usuario_id']
    professor = Usuario.query.get(professor_id)

    turmas_associadas = []
    pontuacoes_por_turma = {}

    if professor:
        # CORREÇÃO AQUI: professor.turmas_associadas já é uma lista (InstrumentedList), não precisa de .all()
        turmas_associadas = professor.turmas_associadas
        for turma in turmas_associadas:
            # Busca as pontuações para cada turma associada, ordenadas por data
            pontuacoes = Pontuacao.query.filter_by(turma_id=turma.id) \
                .order_by(Pontuacao.data.desc()) \
                .all()
            pontuacoes_por_turma[turma.id] = pontuacoes

    return render_template('painel_professor.html',
                           professor=professor,
                           turmas_associadas=turmas_associadas,
                           pontuacoes_por_turma=pontuacoes_por_turma)

# TURMAS
@app.route('/cadastro_turma', methods=['GET', 'POST'])
def cadastro_turma():
    """Lida com o cadastro de novas turmas."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    if request.method == 'POST':
        nome = request.form['nome']
        if Turma.query.filter_by(nome=nome).first():
            flash('Já existe uma turma com este nome.', 'warning')
            return render_template('cadastro_turma.html', nome=nome)

        turma = Turma(nome=nome)
        db.session.add(turma)
        db.session.commit()
        flash(f'Turma "{nome}" cadastrada com sucesso!', 'success')
        return redirect(url_for('cadastro_turma'))
    return render_template('cadastro_turma.html')


@app.route('/visualizar_turmas')
def visualizar_turmas():
    """Exibe todas as turmas cadastradas."""
    # Acesso permitido para moderador, coordenador e professor (se associado)
    if 'usuario_id' not in session:
        flash('Acesso negado. Faça login para visualizar as turmas.', 'error')
        return redirect(url_for('login'))

    turmas = Turma.query.all()
    return render_template('visualizar_turmas.html', turmas=turmas)

# EDITAR TURMA
@app.route('/editar_turma/<int:turma_id>', methods=['GET', 'POST'])
def editar_turma(turma_id):
    """Permite ao moderador editar uma turma existente."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    turma = Turma.query.get_or_404(turma_id)

    if request.method == 'POST':
        novo_nome = request.form['nome']
        if not novo_nome.strip():
            flash('O nome da turma não pode estar vazio.', 'error')
            return render_template('editar_turma.html', turma=turma)

        turma.nome = novo_nome.strip()
        db.session.commit()
        flash('Turma atualizada com sucesso!', 'success')
        return redirect(url_for('visualizar_turmas'))

    return render_template('editar_turma.html', turma=turma)

# EXCLUIR TURMA
@app.route('/excluir_turma/<int:turma_id>')
def excluir_turma(turma_id):
    """Permite ao moderador excluir uma turma existente."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    turma = Turma.query.get_or_404(turma_id)

    # Verifica se há pontuações associadas
    if turma.pontuacoes_da_turma:
        flash('Não é possível excluir a turma pois há pontuações associadas.', 'warning')
        return redirect(url_for('visualizar_turmas'))

    db.session.delete(turma)
    db.session.commit()
    flash(f'Turma "{turma.nome}" excluída com sucesso!', 'success')
    return redirect(url_for('visualizar_turmas'))


# USUÁRIOS
@app.route('/visualizar_usuarios')
def visualizar_usuarios():
    """Exibe usuários (professores e coordenadores) para o moderador."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    usuarios = Usuario.query.filter(Usuario.tipo.in_(['coordenador', 'professor'])).all()
    return render_template('visualizar_usuarios.html', usuarios=usuarios)


@app.route('/aprovar_rejeitar', methods=['GET', 'POST'])
def aprovar_rejeitar():
    """Lida com a aprovação ou rejeição de cadastros pendentes."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    if request.method == 'POST':
        usuario_id = int(request.form['usuario_id'])
        acao = request.form['acao']
        usuario = Usuario.query.get_or_404(usuario_id)
        if acao == 'aprovar':
            usuario.aprovado = True
            flash(f'Usuário {usuario.nome} aprovado.', 'success')
        elif acao == 'rejeitar':
            db.session.delete(usuario)
            flash(f'Usuário {usuario.nome} rejeitado e removido.', 'info')
        db.session.commit()

    pendentes = Usuario.query.filter_by(aprovado=False).all()
    return render_template('aprovar_rejeitar.html', pendentes=pendentes)


@app.route('/aprovar_usuario/<int:usuario_id>')
def aprovar_usuario(usuario_id):
    """Aprova um usuário diretamente."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    user = Usuario.query.get_or_404(usuario_id)
    user.aprovado = True
    db.session.commit()
    flash(f'Usuário {user.nome} aprovado com sucesso!', 'success')
    return redirect(url_for('aprovar_rejeitar'))


@app.route('/rejeitar_usuario/<int:usuario_id>')
def rejeitar_usuario(usuario_id):
    """Rejeita e exclui um usuário diretamente."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    user = Usuario.query.get_or_404(usuario_id)
    db.session.delete(user)
    db.session.commit()
    flash(f'Usuário {user.nome} rejeitado e excluído!', 'info')
    return redirect(url_for('aprovar_rejeitar'))

# PROVAS
@app.route('/cadastro_prova', methods=['GET', 'POST'])
def cadastro_prova():
    """Lida com o cadastro de novas provas."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    if request.method == 'POST':
        nome = request.form['nome']
        tipo = request.form['tipo']
        pontuacao = int(request.form['pontuacao'])
        configuracoes = request.form.get('configuracoes')

        if Prova.query.filter_by(nome=nome).first():
            flash('Já existe uma prova com este nome.', 'warning')
            return render_template('cadastro_prova.html', nome=nome, tipo=tipo, pontuacao=pontuacao,
                                   configuracoes=configuracoes)

        nova_prova = Prova(nome=nome, tipo=tipo, pontuacao=pontuacao, configuracoes=configuracoes)
        db.session.add(nova_prova)
        db.session.commit()
        flash('Prova cadastrada com sucesso!', 'success')
        return redirect(url_for('cadastro_prova'))
    return render_template('cadastro_prova.html')

@app.route('/visualizar_provas')
def visualizar_provas():
    """Exibe as provas cadastradas com opções de filtro."""
    if 'usuario_id' not in session:
        flash('Acesso negado. Faça login para visualizar as provas.', 'error')
        return redirect(url_for('login'))

    filtro = request.args.get('filtro')
    tipo = request.args.get('tipo')
    query = Prova.query
    if filtro:
        query = query.filter(Prova.nome.contains(filtro))
    if tipo:
        query = query.filter(Prova.tipo == tipo)
    provas = query.all()
    return render_template('visualizar_provas.html', provas=provas)

@app.route('/editar_prova/<int:prova_id>', methods=['GET', 'POST'])
def editar_prova(prova_id):
    """Permite editar uma prova existente."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    prova = Prova.query.get_or_404(prova_id)
    if request.method == 'POST':
        prova.nome = request.form['nome']
        prova.tipo = request.form['tipo']
        prova.pontuacao = int(request.form['pontuacao'])
        prova.configuracoes = request.form.get('configuracoes')
        db.session.commit()
        flash('Prova atualizada com sucesso!', 'success')
        return redirect(url_for('visualizar_provas'))
    return render_template('editar_prova.html', prova=prova)

@app.route('/excluir_prova/<int:prova_id>')
def excluir_prova(prova_id):
    """Exclui uma prova."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    prova = Prova.query.get_or_404(prova_id)
    db.session.delete(prova)
    db.session.commit()
    flash('Prova excluída com sucesso!', 'success')
    return redirect(url_for('visualizar_provas'))

# PONTUAÇÕES
@app.route('/lancar_pontuacao', methods=['GET', 'POST'])
def lancar_pontuacao():
    """Lida com o lançamento de pontuações para turmas."""
    if 'usuario_id' not in session or session.get('tipo') not in ['moderador', 'professor']:
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    turmas = Turma.query.all()
    provas = Prova.query.all()

    # Se for professor, filtra turmas associadas
    if session.get('tipo') == 'professor':
        professor = Usuario.query.get(session['usuario_id'])
        if professor:
            turmas = professor.turmas_associadas
        else:
            turmas = []

    if request.method == 'POST':
        turma_id = request.form.get('turma_id')
        provas_ids = request.form.getlist('provas_ids')  # Mudança aqui
        multiplicador = int(request.form.get('multiplicador'))

        if not turma_id or not provas_ids or not multiplicador:
            flash('Por favor, preencha todos os campos.', 'error')
            return render_template('lancar_pontuacao.html', turmas=turmas, provas=provas)

        total_geral = 0  # Para exibir na flash
        for prova_id in provas_ids:
            prova = Prova.query.get(prova_id)
            if prova:
                pontos = prova.pontuacao * multiplicador
                item = prova.nome

                lancamento = Pontuacao(
                    turma_id=turma_id,
                    prova_id=prova.id,
                    item=item,
                    pontos=pontos,
                    multiplicador=multiplicador,
                    professor_id=session.get('usuario_id')
                )
                db.session.add(lancamento)
                total_geral += pontos

        db.session.commit()
        flash(f'{len(provas_ids)} pontuações lançadas com sucesso! Total acumulado: {total_geral} pontos.', 'success')
        return redirect(url_for('lancar_pontuacao'))

    return render_template('lancar_pontuacao.html', turmas=turmas, provas=provas)

@app.route('/historico_pontuacoes')
def historico_pontuacoes():
    if 'usuario_id' not in session:
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    perfil = session.get('tipo')
    turmas = Turma.query.all()
    turma_id = request.args.get('turma_id')

    if turma_id:
        historico = Pontuacao.query.filter_by(turma_id=turma_id).order_by(Pontuacao.data.desc()).all()
    else:
        historico = Pontuacao.query.order_by(Pontuacao.data.desc()).all()

    total_pontos = sum(p.pontos for p in historico)

    return render_template('historico_pontuacoes.html', historico=historico, perfil=perfil, turmas=turmas, turma_id=turma_id, total_pontos=total_pontos)

# ROTA: Associar Professor a Turma
@app.route('/associar_professor_turma', methods=['GET', 'POST'])
def associar_professor_turma():
    """Permite ao moderador associar um professor a uma turma."""
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado. Apenas moderadores podem associar professores a turmas.', 'error')
        return redirect(url_for('login'))

    professores = Usuario.query.filter_by(tipo='professor', aprovado=True).all()
    turmas = Turma.query.all()

    if request.method == 'POST':
        professor_id = request.form.get('professor_id')
        turma_id = request.form.get('turma_id')

        if not professor_id or not turma_id:
            flash('Selecione um professor e uma turma.', 'error')
            return redirect(url_for('associar_professor_turma'))

        professor = Usuario.query.get(professor_id)
        turma = Turma.query.get(turma_id)

        if not professor or not turma:
            flash('Professor ou Turma não encontrados.', 'error')
            return redirect(url_for('associar_professor_turma'))

        # Verifica se a associação já existe
        if turma in professor.turmas_associadas:
            flash(f'O professor {professor.nome} já está associado à turma {turma.nome}.', 'warning')
        else:
            professor.turmas_associadas.append(turma)
            db.session.commit()
            flash(f'Professor {professor.nome} associado à turma {turma.nome} com sucesso!', 'success')

        return redirect(url_for('associar_professor_turma'))

    return render_template('associar_professor_turma.html', professores=professores, turmas=turmas)

# ROTAS DE ASSOCIAÇÃO
@app.route('/visualizar_associados')
def visualizar_associados():
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))
    professores = Usuario.query.filter_by(tipo='professor').all()
    return render_template('visualizar_associados.html', professores=professores)

@app.route('/editar_associacao/<int:professor_id>', methods=['GET', 'POST'])
def editar_associacao(professor_id):
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    professor = Usuario.query.get_or_404(professor_id)
    turmas = Turma.query.all()

    if request.method == 'POST':
        turma_ids = request.form.getlist('turmas')
        professor.turmas_associadas = Turma.query.filter(Turma.id.in_(turma_ids)).all()
        db.session.commit()
        flash('Associações atualizadas com sucesso!', 'success')
        return redirect(url_for('visualizar_associados'))

    return render_template('editar_associacao.html', professor=professor, turmas=turmas)

@app.route('/excluir_associacao/<int:professor_id>')
def excluir_associacao(professor_id):
    if 'usuario_id' not in session or session.get('tipo') != 'moderador':
        flash('Acesso negado.', 'error')
        return redirect(url_for('login'))

    professor = Usuario.query.get_or_404(professor_id)
    professor.turmas_associadas = []  # Remove TODAS as associações
    db.session.commit()
    flash('Associações removidas com sucesso!', 'success')
    return redirect(url_for('visualizar_associados'))


if __name__ == '__main__':
    with app.app_context():
        db.create_all()  # Cria as tabelas no banco de dados, incluindo a nova tabela de associação
    app.run(debug=True)
