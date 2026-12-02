# frozen_string_literal: true
# Visit Ripper's syntax tree. A method name is a possible dispatch target.
require 'ripper'
require 'json'
require 'pathname'

if ARGV == ['--version']
  puts JSON.generate(ruby: RUBY_VERSION, ripper: Ripper::Version)
  exit
end

class SourceParser < Ripper::SexpBuilderPP
  attr_reader :diagnostics

  def initialize(text, path)
    super(text, path)
    @diagnostics = []
  end

  def on_parse_error(message)
    @diagnostics << "#{filename}:#{lineno}: #{message}"
  end
end

class RubyStructure
  def initialize(root, paths)
    @root = root
    @paths = paths
    @nodes = {}
    @edges = []
    @inputs = []
    @diagnostics = []
    @definitions = Hash.new { |hash, key| hash[key] = [] }
    @pending = []
  end

  def extract
    @paths.each { |path| node("ruby:file:#{path}", path, 'file', path, 1) }
    @paths.each do |path|
      @path = path
      file = "ruby:file:#{path}"
      text = File.binread(File.join(@root, path)).force_encoding('UTF-8')
      unless text.valid_encoding?
        @diagnostics << "#{path}: invalid UTF-8 Ruby source"
        next
      end
      parser = SourceParser.new(text, path)
      tree = parser.parse
      unless tree && !parser.error?
        @diagnostics.concat(parser.diagnostics.empty? ? ["#{path}: Ruby parse failure"] : parser.diagnostics)
        next
      end
      @inputs << path
      visit(tree, 'Object', '#', file)
    end
    @pending.each { |reference| resolve(*reference) }
    {nodes: @nodes.values, edges: @edges, inputs: @inputs, diagnostics: @diagnostics}
  end

  private

  def node(id, label, kind, path, line)
    @nodes[id] ||= {id: id, label: label, kind: kind, path: path, line: line}
    id
  end

  def edge(source, target, type, path, line, col, origin, resolution)
    @edges << {source: source, target: target, relation: type, origin: origin, resolution: resolution,
               evidence: {path: path, line: line, byte_column: col + 1, location: "L#{line}:#{col + 1}"}}
  end

  def declaration(name, kind, token, parent)
    line, col = token[2]
    id = node("ruby:#{@path}:#{line}:#{col}:#{name}", name, kind, @path, line)
    @definitions[name] << id
    edge(parent, id, 'defines', @path, line, col, 'syntax', 'resolved')
    id
  end

  def constant(expr)
    return unless expr.is_a?(Array)
    case expr[0]
    when :@const then expr[1]
    when :var_ref, :const_ref then constant(expr[1])
    when :top_const_ref then "::#{expr[1][1]}"
    when :const_path_ref
      prefix = constant(expr[1])
      "#{prefix}::#{expr[2][1]}" if prefix
    end
  end

  def self_ref?(expr)
    expr.is_a?(Array) && expr[0] == :var_ref && expr[1][0] == :@kw && expr[1][1] == 'self'
  end

  def const_leaf(expr)
    expr[0] == :const_path_ref ? expr[2] : expr[1]
  end

  def qualified(scope, name)
    return name.sub(/^::/, '') if name.start_with?('::') || scope == 'Object'
    "#{scope}::#{name}"
  end

  def visit(expr, scope, side, parent)
    return unless expr.is_a?(Array)
    case expr[0]
    when :class, :module
      name = constant(expr[1])
      return unless name
      name = qualified(scope, name)
      container = declaration(name, expr[0].to_s, const_leaf(expr[1]), parent)
      # Bare calls in a class body run with the class object as self.
      visit(expr[-1], name, '.', container)
      return
    when :sclass
      if self_ref?(expr[1])
        visit(expr[2], scope, 'singleton', parent)
      else
        @diagnostics << "#{@path}: dynamic singleton class body omitted"
      end
      return
    when :def, :defs
      explicit = expr[0] == :defs
      ident = explicit ? expr[3] : expr[1]
      recv = explicit ? expr[1] : nil
      owner = scope
      if explicit && !self_ref?(recv)
        owner = constant(recv)
        unless owner
          @diagnostics << "#{@path}:#{ident[2][0]}: dynamic method definition omitted"
          return
        end
        owner = qualified(scope, owner)
      end
      mode = explicit || side == 'singleton' ? '.' : '#'
      key = "#{owner}#{mode}#{ident[1]}"
      method = declaration(key, 'method', ident, parent)
      expr.last(2).each { |child| visit(child, owner, mode, method) }
      return
    when :alias
      fresh, old = expr[1], expr[2]
      if fresh[0] == :symbol_literal && old[0] == :symbol_literal && fresh[1][0] == :@ident && old[1][0] == :@ident
        mode = side == 'singleton' ? '.' : '#'
        ident = fresh[1]
        method = declaration("#{scope}#{mode}#{ident[1]}", 'method', ident, parent)
        @pending << [method, 'aliases', ["#{scope}#{mode}#{old[1][1]}"], old[1][1], @path, *ident[2]]
      end
      return
    when :method_add_arg
      # Parentheses wrap the call. Preserve its arguments when resolving literal imports.
      visit_call(expr[1], expr[2], scope, side, parent)
      visit(expr[2], scope, side, parent)
      return
    when :command, :command_call, :fcall, :vcall, :call
      args = expr[0] == :command ? expr[2] : (expr[0] == :command_call ? expr[4] : nil)
      visit_call(expr, args, scope, side, parent)
      visit(args, scope, side, parent)
      return
    end
    expr.each { |child| visit(child, scope, side, parent) if child.is_a?(Array) }
  end

  def literal_string(args)
    args = args[1] if args && args[0] == :arg_paren
    return unless args && args[0] == :args_add_block && args[1].is_a?(Array) && args[1].length == 1
    literal = args[1][0]
    return unless literal.is_a?(Array) && literal[0] == :string_literal
    content = literal[1]
    return unless content.length == 2 && content[1][0] == :@tstring_content
    content[1][1]
  end

  def visit_call(expr, args, scope, side, parent)
    return unless expr.is_a?(Array)
    case expr[0]
    when :call, :command_call
      receiver, ident = expr[1], expr[3]
      visit(receiver, scope, side, parent)
    when :fcall, :vcall, :command
      receiver, ident = nil, expr[1]
    else
      visit(expr, scope, side, parent)
      return
    end
    return unless ident.is_a?(Array) && ident[2].is_a?(Array)
    name = ident[1]
    line, col = ident[2]
    if !receiver && %w[require_relative require].include?(name)
      argument = literal_string(args)
      target = nil
      if name == 'require_relative' && argument && !Pathname.new(argument).absolute?
        path = Pathname.new(File.join(File.dirname(@path), argument)).cleanpath.to_s
        path += '.rb' unless path.end_with?('.rb')
        target = "ruby:file:#{path}" if @nodes.key?("ruby:file:#{path}")
      end
      target ||= node("ruby:import:#{@path}:#{line}:#{ident[2][1]}", argument || name, 'external', nil, nil)
      edge(parent, target, 'imports', @path, line, col, 'syntax', target.start_with?('ruby:file:') ? 'resolved' : 'unresolved')
      return
    end
    if receiver.nil? || self_ref?(receiver)
      mode = side == 'singleton' ? '.' : side
      keys = ["#{scope}#{mode}#{name}"]
    elsif (recv = constant(receiver))
      parts = recv.start_with?('::') || scope == 'Object' ? [] : scope.split('::')
      key = recv.sub(/^::/, '')
      keys = parts.length.downto(0).map { |size| "#{(parts.first(size) + [key]).join('::')}.#{name}" }
    else
      keys = [] # Receiver type or reflective dispatch requires runtime information.
    end
    @pending << [parent, 'calls', keys, name, @path, line, col]
  end

  def resolve(source, relation, keys, name, path, line, col)
    # When a lexically nearer constant exists, Ruby will not dispatch through
    # the same-named outer constant merely because it defines this method.
    if keys.length > 1
      nearest = keys.find { |key| @definitions.key?(key.split('.', 2).first) }
      keys = [nearest] if nearest
    end
    candidates = keys.flat_map { |key| @definitions.fetch(key, []) }.uniq
    if candidates.empty?
      target = node("ruby:unresolved:#{source}:#{line}:#{name}", name, 'external', nil, nil)
      edge(source, target, relation, path, line, col, 'static_resolution', 'unresolved')
    else
      candidates.each { |target| edge(source, target, relation, path, line, col, 'static_resolution', 'possible') }
    end
  end
end

request = JSON.parse(STDIN.read)
puts JSON.generate(RubyStructure.new(request.fetch('root'), request.fetch('files')).extract)
