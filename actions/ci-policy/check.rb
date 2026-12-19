require 'yaml'

def validate(node)
  if node.mapping?
    keys = node.children.each_slice(2).map { |key, _| key.value }
    abort 'Duplicate YAML key' unless keys.uniq == keys
  end
  node.children&.each { |child| validate(child) }
end

def read_config(path)
  abort 'Expected regular file' unless File.file?(path) && !File.symlink?(path)
  source = File.read(path)
  tree = YAML.parse_stream(source)
  abort 'Expected one YAML document' unless tree.children.size == 1
  validate(tree)
  YAML.safe_load(source, aliases: true)
rescue StandardError
  abort 'Invalid YAML configuration'
end

abort 'Unexpected symlink' if %w[.github .github/workflows].any? { |p| File.symlink?(p) }
files = Dir['.github/dependabot.{yml,yaml}']
abort 'Expected one Dependabot config' unless files.size == 1
config = read_config(files.first)
covered = config['version'] == 2 && config.fetch('updates', []).any? do |item|
  item['package-ecosystem'] == 'github-actions' &&
    Array(item['directories'] || item['directory']).include?('/') &&
    item.fetch('open-pull-requests-limit', 5).positive? &&
    %w[daily weekly monthly quarterly semiannually yearly cron].include?(item.dig('schedule', 'interval'))
end
abort 'Enable Dependabot for GitHub Actions at /' unless covered

Dir['.github/workflows/*.{yml,yaml}'].each do |path|
  read_config(path).fetch('jobs').each_value do |job|
    [job, *job.fetch('steps', [])].each do |entry|
      ref = entry['uses'].to_s
      next unless ref.match?(%r{\Aprzemekp95/pipeline-templates[/@]}i)
      abort 'Pin shared actions to full commit SHA' unless ref.match?(/@[a-f0-9]{40}\z/i)
    end
  end
end
puts 'Shared references and Dependabot coverage checked'
